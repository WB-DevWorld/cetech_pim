# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Write-ups proposed by an AI provider, from evidence, for a person to accept.

Frank's rule (28 Nov 2026): evidence, then what was read from it, then a proposal, then a
person's approval, then publication. AI is never the authority for a product fact. An unknown
stays empty and is listed as a question.

- `settings`: the switch, the provider, the prices, and the spending limits (a permit is held
  for each call before it is made).
- `prompts`: the named, versioned prompts and the request built from the chosen evidence only.
- `photos`: the prompt that reads the photos of a check-in; `local_words`: the one for a place.
- `refining`: the fixed rules for refining a picture (D78), and the picture as it is sent.
- `page`: the suggestions as the simple product page shows them, beside each box.
- `caller`: the one module of the PIM that makes an outside call. Nothing else may.
- `proposals`: runs, one product or many, in the background; each answer is checked and kept as
  a proposal whose values name their evidence.
- `risk`: which values are for a specialist.
- `decisions`: the screen's server side: accept, change or refuse each value.
"""
