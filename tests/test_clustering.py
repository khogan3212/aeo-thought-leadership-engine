import pytest
from cluster_claude import cluster, dedupe_key, is_customer_signal
from cluster_themes import THEME, UNMAPPED, assign
from conftest import FakeGemini, signal

from execution.clustering import cluster_signals as emb
from execution.utils.settings import config
from execution.utils.textmatch import is_question, matches, numbers_in

COLD, COUNT = "Keeping the cold chain honest from dock to door", "Getting the stock count to match the shelf"
REORDER, CREW = "Reordering before the shelf runs empty", "Keeping drivers and pickers past the first season"


def test_terms_match_whole_words_unless_starred():
    assert matches("the ROUTES today", ["routes"]) and not matches("unroutes", ["routes"])
    assert matches("expiring soon", ["expir*"]) and not matches("expiring soon", ["expir"])
    assert matches("I can’t work out why", ["can't work out"])
    assert not matches("anything", [])


def test_small_helpers():
    assert is_question("How to count") and is_question("Really?") and not is_question("However you count")
    assert numbers_in("1,940 wholesalers, 6.2 million, 18%.") == {"1940", "6.2", "18"}


@pytest.mark.parametrize("text, theme", [
    ("Our chiller log is on paper", COLD),
    ("Cycle counts with a barcode", COUNT),
    ("Is our forecast any good for the warehouse?", REORDER),
    ("Is our forecast any good?", UNMAPPED),                       # needs a word from our market
    ("Is there a forecast for the coast this weekend, from the depot?", UNMAPPED),  # reviewed by hand
    ("Cold chain giveaway", UNMAPPED),                             # noise
    ("Как вы считаете остатки, stocktake", UNMAPPED),              # mostly another script
    ("", UNMAPPED)])
def test_assign(text, theme):
    assert assign(text) == theme


def test_search_queries_count_as_in_market():
    assert assign("reorder point calculator online", "gsc") == assign("lead time tracker", "gsc") == REORDER
    assert assign("lead time tracker") == UNMAPPED


def test_every_theme_is_well_formed():
    pillars = range(len(config("pillars")["pillars"]))
    assert all(t["pillar"] in pillars and t["keywords"] and t["buyer_question"] and t["buyer_concern"] for t in THEME.values())
    named = [n for f in ("cluster_supports", "recommended_prompts") for n in config(f) if not n.startswith("_")]
    assert set(named) <= set(THEME)


@pytest.mark.parametrize("text, title, expected", [
    ("How do we show the chiller stayed cold?", "Demo", True),
    ("We are worried about the count", "Demo", True),
    ("The weather has been lovely", "Demo", False),
    ("Can you resend the invoice?", "Demo", False),
    ("How do we show the chiller stayed cold?", "[Team] role practice", False)])
def test_customer_call_filter(text, title, expected):
    assert is_customer_signal(signal(text, "calls", "sales_call_signal", call_title=title)) is expected


def test_cluster_counts_dedupes_and_respects_reviews():
    sigs = [signal("How often should a cycle count run?"), signal("How often should a cycle count run??", "reddit", "external_question"),
            signal("Phantom stock again", "calls", "sales_call_signal", call_title="Demo"),
            signal("Our stock count is a problem", "calls", "sales_call_signal", call_title="Demo"),
            signal("Tracked prompt about a stock count", "ai_visibility", "ai_visibility"),
            signal("Where do you start looking?", "reddit", "external_question", title="Phantom stock on oil"),
            signal("A chiller question for review?"), signal("Another stocktake?")]
    by_name = {c["representative_text"]: c for c in cluster(sigs, {sigs[6]["signal_id"]: COUNT, sigs[7]["signal_id"]: "drop"})}
    c = by_name[COUNT]
    assert c["total_signals"] == 4 and c["source_distribution"] == {"calls": 1, "forums": 2, "reddit": 1}
    assert (c["internal_count"], c["external_count"]) == (1, 3)
    assert by_name[UNMAPPED]["total_signals"] == 1 and by_name[UNMAPPED]["pillar"] is None
    assert COLD not in by_name


def test_dedupe_key_uses_the_opening_sentence():
    assert dedupe_key(signal("How do you count a mixed pallet? Asking here.")) == dedupe_key(signal("How do you count a MIXED pallet? Other text"))
    assert dedupe_key(signal("Really? One")) != dedupe_key(signal("Really? Two"))


def test_embedding_clusters_group_shared_words_and_respect_the_cap():
    texts = ["stock count every morning", "stock count each morning", "driver rota for nights", "stock count morning"]
    vecs = emb.embed_texts(texts)
    assert emb.cluster_embeddings(vecs, 0.5, 10) == [0, 0, 1, 0]
    assert emb.cluster_embeddings(vecs, 0.5, 2) == [0, 0, 1, 2]
    assert emb.cosine_sim([0, 0], [1, 1]) == 0


def test_embedding_label_uses_the_model_when_there_is_one():
    assert emb.label_for(["bb", "a"]) == "a"
    assert emb.label_for(["bb", "a"], FakeGemini(" Counting stock ")) == "Counting stock"
