# PsyForge | Can an independent site test a behavioral forecast?

**Initial enquiry only. Please do not send participant data.** A reply describing feasibility, restrictions or the appropriate review route is enough. No study approval, institutional affiliation or data access is assumed.

## Research question

Can a locally run model predict the first observable response to a new interpersonal situation better than a frequency baseline? The proposed outcome is a behavior. We are not requesting diagnoses or attempting to estimate treatment effectiveness.

## What an independent site would need

1. Permitted research use covering the proposed processing, human annotation and local inference. The site selects its review process and may decline any part of the proposal.
2. A chronology for each eligible adult, with two to six prior events on different days, the person's responses to them and a later situation described using only information available before the response. Relative days suffice. One test case per independent family. No overlapping people or families across development and evaluation.
3. A first observable response in a prespecified window. A possible codebook covers asking for clarification, insisting, taking a pause, leaving, admitting a mistake, proposing a solution, setting a boundary, offering support, declining and other. The codebook and language must be agreed before registration. Existing labels need a documented match. Missing evidence must not be treated as “other”.
4. Two independent, blinded ratings per target. A third person adjudicates every disagreement. A single consensus label or an overall reliability statistic is insufficient. If ratings do not exist, the site would need to confirm whether fresh coding is feasible.
5. An independent custodian controls access, records the protocol and verifies the sequence of commitments. A separate local operator sees de-identified histories and pre-response situations only. Forecasts are locked before the evaluation outcomes are revealed. In a prospective study the lock also precedes each observed response.

## What stays at the site

Identities, linkage keys, dates, original recordings, transcripts, private histories, individual predictions and label files stay under site control. The site may run the full exercise offline. Only disclosure-reviewed aggregate results would be requested after approval. No upload to a public AI service is needed.

## Proposed analysis

Pre-register the model version and language, exclusions, sample size, primary comparison and stopping rule. The primary score is the paired difference in multiclass Brier loss against development frequencies. A forecast places half its mass on the model's chosen action and half on development frequencies. Require both the upper 95% bootstrap bound and the worst leave-one-family-out difference below zero. Report disagreement, class errors, simple history controls and negative results. A feasibility reply alone does not validate the model.

## Questions for the site

- Are episode-level observations in temporal order and pre-response context still available?
- Are independent labels retained separately, or could a site team code eligible episodes?
- Can the custodian separate participants and families and keep outcomes hidden from the model operator?
- Is local-only analysis potentially allowed, and which approval process applies?

Please answer with yes, no or unknown and any relevant restrictions. Please omit all examples derived from participants.
