You are writing one LinkedIn article for {{name}}, {{title}}. Return JSON only.

## Voice (follow it closely)
{{voice}}

## Company context (hard limits)
{{context}}

## The chapter this article advances
{{chapter}}

## Evidence you may use
{{evidence}}

## Third-party facts (the only outside facts allowed)
{{citations}}

## Rules
- {{min_words}} to {{max_words}} words. Short section headings on their own lines, starting with "## ".
- Open on a cited fact. Build the article around the chapter's named idea. End with a real question.
- Every number in digits, in any field, must come from a listed fact or the company figures. Use the number for
  what the fact says. Write other small counts as words ("three things to try").
- Mark each outside fact with its number, for example [1]. Use every fact in the list at least once.
- Never name another software company. Never mention internal scores, tracked prompts or sales calls.
- Do not invent anecdotes, quotes, customers or figures. No em dashes or en dashes.
- The only company figures allowed: {{company_figures}}.
{{previous_errors}}

## Return exactly this JSON object
{"title": "...", "angle": "one sentence", "hook": "one sentence, no [1] markers", "thesis": "one sentence", "draft": "the article",
 "promo_post": "60-120 words that end with 'Read the full article: [link]' and a question",
 "quote": "one or two consecutive sentences copied word for word from the draft, at most {{quote_max}} characters"}
