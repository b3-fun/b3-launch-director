# Launch Director Editorial & Grounding Rubric

Score the generated launch kit from 0.0 to 1.0 across four dimensions:

1. **Factual grounding (0.30)**: Every concrete claim (timings, pricing, license, technical mechanism, architecture) matches the scraped product input without inventing unverified metrics, customers, or benchmarks.
2. **Show HN authenticity (0.25)**: The `show_hn.title` starts with `Show HN:`, stays within 80 characters, states concretely what the software does, and avoids marketing adjectives. The `show_hn.body` reads like an engineer explaining what they built, why they built it, and one real tradeoff or request for feedback.
3. **Zero AI slop (0.25)**: The X thread, LinkedIn post, and maker comment avoid promo clichés ("excited to announce", "game-changer", "seamless", "revolutionize", "unlock", "Thread 🧵", one-word LinkedIn staircases). Every X post stays at or below 280 characters.
4. **Competitive clarity (0.20)**: The competitor matrix connects real Hacker News discussions to concrete strengths, gaps, and a falsifiable edge for the product being launched.

Pass threshold: 0.70.
