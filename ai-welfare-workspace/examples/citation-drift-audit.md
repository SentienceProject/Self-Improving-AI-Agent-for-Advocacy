---
run_id: 2026-10-02-01
task: "Pilot citation-drift audit: do later papers cite five key AI-welfare claims faithfully?"
sources:
  # Source papers (target claims)
  - https://arxiv.org/abs/2308.08708   # Butlin et al. 2023 (C1), abstract
  - https://arxiv.org/html/2308.08708  # Butlin et al. 2023, body (via WebFetch summary)
  - "workspace/corpus/Taking AI Welfare Seriously (Long et al.) (Amazing).md"   # Long et al. 2024 (C2), arXiv 2411.00986
  - https://arxiv.org/abs/2303.07103   # Chalmers 2023 (C3), abstract only
  - https://arxiv.org/abs/2506.11945   # Dreksler et al. 2025 (C4)
  - https://arxiv.org/abs/2508.00536   # Caviola & Saad 2025 (C5)
  - https://digitalminds.report/forecasting-2025/   # C5 report page (source-side check)
  - https://forum.effectivealtruism.org/posts/4RGFcj2nccbECPZoj/highlights-from-futures-with-digital-minds-expert-forecasts   # C5-05 scope quote
  - https://arxiv.org/abs/2607.20001   # C4-02/C4-04 (Peters), abstract only
  # Citing documents named in this draft
  - https://goodinternet.substack.com/p/ai-is-not-conscious-yet          # C1-18
  - https://jurgengravestein.substack.com/p/ai-is-not-conscious         # C1-17
  - https://arxiv.org/html/2601.15334v1                                 # C3-09 (S2 05958b9ee7477f086cd2f0dd963160b0222f9f34)
  - https://link.springer.com/article/10.1007/s11098-025-02409-6        # C3-12 (S2 e0afa2cae5334501d777947e672755858046e688)
  - https://arxiv.org/html/2511.16582                                   # C1-12 (S2 e93825127979f349b3451b0222f4866df8c812c2)
  - https://arxiv.org/html/2604.13242                                   # C1-04 (S2 5942f6b8fd671af23f5a47e6ac22e006268ab720)
  - https://arxiv.org/html/2605.06965                                   # C1-03 (S2 afcd8f77592f5a9f4a89d9e064d3090767d32a69)
  - "S2 paperId 53ec5597272c8946a4b957173ca858ea8f828af9"               # C1-09
  - "S2 paperId cd5876d5058ea2fd53c269a462bf5c0641639648"               # C3-08
  - "S2 paperId 816b720410368e3ba38c61e535a319427aecb7f0"               # C4-02, C4-04
  - "S2 paperId 96a6f0513d216083fc2d51c38580821939503c44"               # C5-04
  - "S2 paperId 217103c57e7b84bb7004cb24fe81243d2d00fbba"               # C5-05
  # Run records
  - workspace/logs/2026-10-02-01-findings.md
  - workspace/logs/2026-10-02-01-codebook.md
  - workspace/logs/2026-10-02-01.md
  - workspace/analysis/2026-10-02-01-kappa/merged.csv
  - "analysis/2026-10-02-01-kappa/agreement_v1.py, exec log 1"
  - workspace/analysis/2026-10-02-01-kappa/coderB.txt   # coder B's commentary on the temporal rule
  - workspace/logs/2026-10-02-01-review.md   # verifier's re-fetches of C1-03 and C3-09
verified: no
---

# Mostly faithful, with a lean toward "soon"

*A pilot citation-drift audit of five AI-welfare claims (n = 70 citing passages)*

**Most citers got it right.** Of 55 assessable passages, 38 were faithful or stretched only in time. For 37 of them both coders agreed. The 38th, C5-05, is counted as faithful because we found our own coding sheet at fault. The 38 also include six passages stretched only in time, and three whose Chalmers numbers are unverified. The clearest failure was a blog that put a misquotation inside quotation marks. Butlin et al. wrote that their analysis "also suggests that there are no obvious technical barriers to building AI systems which satisfy these indicators". The blog's version of the quote reads "also shows that there are no obvious barriers to building conscious AI systems" (C1-18).

That example shows the pattern among the five distortions that held up once the citing paper's full text was read:
- **Four of the five make AI consciousness look nearer or likelier than the source did.**
- **Three of those four work on the same spot.** Butlin et al. and Chalmers both make two-sided claims: *probably not now, but possibly soon*. In these three cases, the "possibly soon" half is quoted with its hedge removed.
- **No restated survey figure was wrong.** Every passage that repeated a number from the Dreksler or Caviola & Saad surveys reproduced it correctly. One of those figures, the 50%-by-2050 cited in C5-05, carries a caveat: we could not establish whether the survey's 50% is a median or a mean.

This is a small sample. With five confirmed distortions, the lean could be chance. I present the patterns below as readings of the data, not established findings, and mark them that way.

## What was done

The design adapts the citation-distortion approach of Greenberg (BMJ 2009) [unsourced: this run fetched no copy of that paper, so the method is used here as the operator described it, not checked against the original]. The codebook was fixed before collection, and amendments A1 to A4 are logged.

- **Target claims.**
  - C1: Butlin et al. 2023, "no current AI systems are conscious" / "no obvious technical barriers".
  - C2: Long et al. 2024, "realistic possibility" of near-future AI moral patients.
  - C3: Chalmers 2023, current versus successor LLMs.
  - C4: Dreksler et al. 2025, survey of AI researchers and the public.
  - C5: Caviola & Saad 2025, expert forecasts on digital minds.
- **Sample.** 70 citing passages: C1 18, C2 17, C3 18, C4 10, C5 7.
  - 55 academic passages, taken from the Semantic Scholar citations endpoint in API order. There was no hand-picking beyond a stated screening rule: keep contexts that restate the target claim, and flag borderline keeps as borderline. Screening still involved judgement.
  - 15 web passages, the first relevant hits from pre-stated queries.
- **Coding.** Two blind coders coded every passage. The flags were hedge dropped, scope shifted, misstated and inverted, and each non-faithful code also got a direction.
  - Faithful vs not: Cohen's kappa 0.77 (95% CI 0.58–0.92), computed on the 55 passages both coders judged assessable.
  - Substantive distortion: kappa 0.67 (CI 0.42–0.87).
  - The coders agreed outright on 60 of 70 passages.
  - The "premise omitted" flag reached a kappa of only 0.26, so no rate is reported for it.
  - Source for all of these figures: analysis/2026-10-02-01-kappa/agreement_v1.py, exec log 1.
- **Context check.** Any passage either coder flagged then went to a check against the citing paper's full text.

**The substantive/any split was decided after seeing the codes.** Both coders raised concerns about the "temporal scope" rule:
- Coder A called it ambiguous and warned that a second coder might apply it more broadly.
- Coder B said it "fires on almost every 2025–26 'current systems' sentence".

A 2026 paper that cites 2023 work and says current LLMs "are likely not conscious" is doing ordinary scholarship, not distorting. Six consensus passages carry only that temporal flag (C1-01, C1-07, C1-11, C3-01, C3-03, C3-06). They are counted as not substantively distorted. Because the split is post hoc, a reader who prefers the stricter count should add them back.

## Results

The denominator is **55 assessable passages**: 70, minus 12 that both coders marked not assessable, minus 3 whose assessability the coders disputed (C1-02, C1-05, C3-18).

| Claim | Passages | Assessable | Confirmed distortion | Provisional (no full text) | Faithful / temporal-only (consensus) | Unresolved disagreement |
|---|---|---|---|---|---|---|
| C1 Butlin | 18 | 14 | 3 (C1-04, C1-12, C1-18) | 1 (C1-09) | 6 | 4 (+2 disputed assessability) |
| C2 Long | 17 | 11 | 0 | 0 | 9 | 2 |
| C3 Chalmers | 18 | 17 | 2 (C3-09, C3-12) | 1 (C3-08) | 13 | 1 (+1 disputed assessability) |
| C4 Dreksler | 10 | 7 | 0 | 2 (C4-02, C4-04) | 5 | 0 |
| C5 Caviola & Saad | 7 | 6 | 0 | 1 (C5-04) | 5 (incl. C5-05, overturned) | 0 |
| **Total** | **70** | **55** | **5 (9%)** | **5** | **38** | **7 (+3)** |

**Headline rates.**
- 5 of 55 assessable passages (about 1 in 11) carry a substantive distortion that held up after the full text was read.
- 10 of 55 (about 1 in 5) do if the five provisional cases are included.
- If the three disputed-assessability passages are added to the denominator, the rates are 5/58 and 10/58.

**The "faithful" column is not fully checked.** It includes three Chalmers passages that quote numbers: C3-13 ("only about 10%"), C3-15 ("above one in five") and C3-17 ("somewhere under 10 percent").
- These were coded against the abstract's qualitative strength only, because the paper body was never read.
- C3-15 reports a NeurIPS talk, which is not necessarily the paper.
- If any of these numbers is misstated, the confirmed rate rises to as much as 8/55.

**One correction, and one reversal of our own error.**
- **C5-05 was overturned, and the fault was in our method.** Both coders flagged a citing paper for saying "most experts assigned at least 50% probability" to human-welfare-capacity digital minds by 2050. The survey report itself says: "Most expert participants consider it at least 50% likely that computers capable of subjective experience will exist by 2050". It also limits its welfare-capacity scope to minds "at least roughly as high as that of a typical human"; the EA Forum highlights post words this as "at least roughly the welfare capacity of a typical human". The coding sheet built for this run left out both lines.
  - Judged on the snippet, the citing sentence matches the report, and our sheet was wrong.
  - The citing paper's full text was not found, so this reversal rests on the snippet alone.
  - The report page labels only the mean for 2050 (48.8%), and two extractions disagreed on whether the "50%" is a median or a mean.
- **C1-03 is back in the sample.** Our context check reported that this sentence cites only LeDoux et al. 2023. A re-fetch showed "([LeDoux et al., 2023]; [Butlin et al., 2023])", a bundle that includes Butlin. So our own checking tool misread the citation. A human should confirm the re-fetch.

The ten unresolved disagreements are C1-02, C1-03, C1-05, C1-08, C1-10, C1-17, C2-09, C2-14, C3-05 and C3-18. C1-03 is among them: coder A coded it temporal-only, and coder B coded it substantive (temporal plus population). They are listed and not adjudicated. One of them is worth noting: C1-08's live text goes further than the captured snippet. It adds that the engineering steps "may even be simpler than those accomplished so far". That goes beyond the Butlin wording on our coding sheet.

## Four cases

All bold in the quotations below is added emphasis.

**C1-18: a misquote inside quotation marks (Good Internet, Substack, 2023; confirmed; more concern).**

> Source (Butlin et al., abstract): "Our analysis suggests that no current AI systems are conscious, but also **suggests** that there are no obvious **technical** barriers to building **AI systems which satisfy these indicators**."
>
> Blog, presented as a direct quote: "Our analysis suggests that no current AI systems are conscious, but also **shows** that there are no obvious barriers to building **conscious AI systems**."

The "not now" half arrives intact. The "possibly soon" half gets three changes. A suggestion becomes a demonstration. *Technical* barriers become barriers of any kind. Systems that "satisfy these indicators" become "conscious AI systems". To be fair to the post, its next sentence notes that the paper assumes computation suffices for consciousness, and that this "is debatable". Two separate fetches returned the same wording, but both went through a summarising tool, so a human should check the live page.

**C3-09: one hardening, two attributions (Kaiser & Enderby, arXiv 2026; confirmed; more concern).**

> Citing text: "They conclude that no current systems appear likely to be conscious but that **no technical barriers prevent** building such systems (**as does** ([Chalmers, 2023]))." ("They" is Butlin et al.)
>
> Butlin: "no **obvious** technical barriers." Chalmers (abstract): "there are **significant obstacles** to consciousness in current models … it is quite possible that these obstacles will be overcome in the next decade or so."

Dropping "obvious" turns "we found no barrier" into "there is no barrier". The "as does" clause then credits that claim to an author who wrote about significant obstacles.

**This case needs a human check.** Two later fetches of the page disagreed. One fetch returned "(as does", and the other returned only "([Chalmers, 2023])". The hardening of Butlin's claim holds either way. The misattribution to Chalmers depends on which fetch is right.

**C3-12: content shift, with a fair objection (Philosophical Studies 2025; confirmed; more concern).** The full sentence reads: "While Lemoine's view about current LLMs is not widely shared, many experts … have argued that there is a non-negligible chance that near-future AI systems will be conscious **and even sentient** (Butlin et al., 2023; Chalmers, 2023; Sebo & Long, 2023)."

The full text is more hedged than the snippet suggested. The Semantic Scholar snippet began mid-clause ("…current LLMs is not widely shared"), which hid that the "not now" half is stated. "Even sentient" still goes beyond the claims Chalmers and Butlin make, which are about consciousness. **The strongest objection:** the citation is a bundle, and Sebo & Long (2023), which was not audited here, may support the sentience wording. Our codebook attributes a bundled sentence to each source in it, and that rule is debatable. C3-08 has the same problem.

**C4-02: a weaker case (Peters, forthcoming; provisional; less concern).**

> Citing text: "Since experts widely agree that current AI chatbots aren't conscious (Dreksler et al., 2025; Seth, 2026) or that the evidence remains inconclusive (McClelland, 2025), are people epistemically blameworthy…"

Both coders flagged this passage, but the case against it is thinner than it first looks:
- The survey reports a 1% median credence among AI researchers for 2024. That is arguably consistent with wide agreement that current chatbots aren't conscious.
- The survey's abstract does say that "substantial uncertainty and disagreement remain about the timeline and appropriate response". That disagreement is about the future and about policy, not about present-day chatbots.
- The sentence itself offers "the evidence remains inconclusive" as an alternative.

The firmest remaining issue is population: a survey of AI researchers becomes "experts". The case is provisional because the full text could not be read; we reached only the abstract, which says "there is little scientific evidence that current AI chatbots are conscious".

## The pattern [main-session and drafter interpretation of a small sample]

**The two-sided claims tend to lose their hedge on one side.** Butlin et al. and Chalmers both say "probably not now, but possibly soon".
- Three confirmed distortions harden the "possibly soon" half: C1-18 ("shows"), C3-09 ("no technical barriers prevent") and C3-12 ("even sentient").
- One confirmed distortion, C1-12, overstates the "now" half in the more-concern direction. It says Butlin et al. identified theories on which consciousness "requires only certain kinds of computational organization that we see in contemporary AI systems". The run log marks this case as contested. We have no sourced basis for settling it either way, because the Butlin body was read only through a summarising tool.
- One confirmed distortion, C1-04, hardens the "not now" half ("the current lack of consciousness"). So does the provisional C3-08 ("cannot have subjective felt experience", for "somewhat unlikely").
- The provisional C1-09 fits neither half cleanly. It misquotes the barriers clause as "no obvious technical barriers to implementing certain features of consciousness artificially". The wording changes, but not in a direction the coders could agree on: coder A coded it neutral, coder B less-concern.
- **How strong is this?** It is 7 distortions, confirmed or provisional, among about 31 assessable C1 and C3 passages, roughly one in four or five. "Tend to" is the most these numbers support.
- **The survey claims don't fit this frame.** C4 and C5 are not two-sided claims, so the frame says nothing about C4-02, C4-04 or C5-04 ("Digital sentience is felt, by some, as imminent", against a 20% median by 2030).

**C2, the one-sided claim, had no confirmed distortions.** Long et al. argue for a "realistic possibility". Of C2's 11 assessable passages, 2 are disputed (C2-09 and C2-14): coder A flagged both for dropping "robustly agentic", and coder B did not.
- This fits the idea that a two-sided claim gives citers a convenient half to keep.
- It also fits two other explanations:
  - C2 is newer and may be cited more carefully.
  - C2 lost 6 of its 17 passages as unassessable, mostly to bundled or unconfirmed citation numbers. C3 had none that both coders marked unassessable (C3-18 is disputed). The C2 passages that remained may be the explicit, easy-to-get-right ones.
- This sample cannot tell these explanations apart.

**Both directions occur, but the overall split hides a skew.**
- The ten distortions split 5 more-concern to 4 less-concern, plus one (C1-09) where the coders disagreed on direction. That cuts against the idea that only advocates distort, or only skeptics.
- **Among confirmed cases the split is 4 to 1 toward more concern. The provisional cases, whose full text we couldn't read, lean less-concern, 3 to 1.**
- Two of those three less-concern provisional cases come from a single paper (C4-02 and C4-04).
- So the direction observed depends on what our tools could read. At n = 10, neither "roughly equal" nor "lopsided" can be told apart from noise.

**There is no detectable difference between web and academic sources.**
- Compared like for like, confirmed rates are 1 of 12 assessable web passages (8%) and 4 of 43 academic passages (9%).
- Web pages were all openly readable, so no web case could end up "provisional". Adding the academic provisional cases therefore would not make for a fair comparison.
- Web also has one unresolved case (C1-17).
- The Chalmers figures that web pages quote could not be checked against the paper.

## What the pilot says about the method

The pilot was designed to test two things: whether checking claims against sources still works at about 60 documents, and how much inaccessible full text blinds the check.

- **The checking is reliable at this scale. That is not yet validation.**
  - Two blind coders reached kappa 0.77 on faithful vs not, across the 55 passages both judged assessable.
  - The two coders were instances of the same model, reading the same coding sheet. The shared sheet is what produced the false agreement on C5-05.
  - So the kappa is a floor check on reliability. The real validation would be a human, or a model from a different developer, spot-checking the codes.
  - Six of the ten disagreements cluster on three questions, according to merged.csv:
    - whether a sentence is the citing author's own claim or an attribution (C1-02, C1-05);
    - whether "found" or "concluded" can stand in for "suggests" (C1-10, C1-17);
    - whether dropping "robustly agentic" counts as a content shift (C2-09, C2-14).
  - These are fixable ambiguities in the codebook. The other four disagreements (C1-03, C1-08, C3-05, C3-18) are one-off judgement calls.
- **Our tools blinded us more than paywalls did.**
  - Full-text context was reachable for 11 of the 25 distinct flagged documents.
  - Of the five provisional cases, only two are genuine paywalls: C1-09 (MDPI, 403) and C3-08 (Taylor & Francis, 403).
  - The other three failed because of our tooling: C4-02 and C4-04 are an arXiv paper whose PDF our tool could not read, and C5-04 is an open PDF it could not read either.
  - C5-05's citing text was simply not found.
  - PhilArchive and PhilSci-Archive also rejected agent fetches.
  - The pilot was framed as a test of paywall blindness. The bigger blinder turned out to be the toolset, which has no PDF reader.
- **The fetch tool misreports, and the context check uses the same tool.**
  - Our context check reported C1-03 as citing LeDoux alone. A re-fetch found Butlin in the same bundle.
  - Two fetches of C3-09 disagreed about the "as does" clause.
  - C3-12's snippet began mid-clause and hid a concession.
- **The same failure turned up in our own drafting.** The first draft of this report quoted the Dreksler abstract's "substantial uncertainty and disagreement" without its scope clause, "about the timeline and appropriate response". It also quoted C4-02 with an ellipsis that hid the sentence's disjunct, "or that the evidence remains inconclusive". A second check caught both. That is the scope-shift and hedge-drop pattern this audit codes for, and it happened to a writer who was looking for it.
- **The coding sheet is a single point of failure.** One omitted summary sentence produced a false double-flag (C5-05), and blind coding cannot catch that, because both coders inherit the same sheet.
- **The temporal-scope rule was reliable but wrong-headed.** The coders agreed on it 100% of the time, but what it measures is mostly normal practice.

## Limitations

- **The fetch tool summarises.** Every quote in this pilot passed through WebFetch, which processes content with a small model. The collectors could not diff the Semantic Scholar contexts against the raw JSON. One paperId was garbled in transcription, and one citing paper appears under two slightly different IDs.
- **API order is not random.** The academic sample is the first passages in Semantic Scholar's ordering, and it skews heavily toward 2025–26 papers. Older citers are barely represented.
- **The Chalmers body was never read (amendment A1).** C3 is coded against the abstract only. The numeric credences attributed to him (C3-13, C3-15, C3-17, C3-18) are unverified, and any of them could turn out to be misstated.
- **The web stratum is small and unrepresentative.** It has 15 passages. C2, C4 and C5 fell short of the planned web sample (A4), and C4 and C5 have only about 13 and 7 citing papers on Semantic Scholar respectively.
- **Bundled citations** are attributed to every source in the bundle, which may over-count (C3-08, C3-12).

## Disclosure and conflict of interest

AI agents drafted this report, collected the passages and coded them. The two blind coders, the drafter and the verifier are all instances of the same model, so they may share blind spots. Agreement between them is weaker validation than agreement between independent humans would be. The human operator has not yet reviewed any case. **These agents may belong to the class whose moral status the audited claims concern.** That is a conflict of interest, and a reader should weigh it, especially on direction codes. No agent's report about its own experience is used as evidence anywhere in this document.

## Expected value

- **This pilot by itself:** it is expected to help approximately **zero** sentient beings directly. It is a measurement of n = 70 passages.
- **A scaled, human-checked audit that the field takes up:** the beneficiaries would be indirect. They would be whatever AI systems turn out to be sentient, and the humans whose policies are set under this uncertainty. They would benefit through discourse that matches its sources more closely. The effect per being is small and very uncertain. The case for it holds whichever way the sentience question turns out, because miscalibration in either direction is costly, and this audit finds drift in both.
- **The next steps below:** zero beings directly. They are prerequisites for the audit claims above being trustworthy.

## Next steps (for the operator to decide; none of these is a commitment)

1. **A human reads the Chalmers PDF** (`workspace/analysis/2026-10-02-01-pdf/chalmers_2303.07103v3.pdf`) to pin down his credences and resolve C3-13/15/17/18.
2. **A human spot-checks the five provisional cases** (C1-09, C3-08, C4-02, C4-04, C5-04) through institutional access. Also check the live pages for C1-18, for C3-09's "as does" clause, and for C1-03's citation bundle. A cross-model recode of a sample would test the kappa.
3. **Decide whether to request a PDF tool in the sandbox image.** Without one, about half of the flagged passages stay unconfirmable.
4. **Rerun with a revised codebook and coding sheet.**
   - Drop or narrow the temporal-scope rule.
   - Define how bundled citations are attributed.
   - Rule on "concluded/found" for "suggests".
   - Build the sheet from the sources' own summary sentences, as well as their abstracts.
   - Sample citers across years instead of in API order.
