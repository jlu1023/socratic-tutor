---
title: "COURSE101 Lecture 1 Overview - Axioms"
type: moc
primer: true
course: COURSE101
module: "Axioms"
unit: 1
sources: []
created: 2026-01-01
updated: 2026-01-01
status: growing
---

# COURSE101 Lecture 1 Overview - Axioms

**The question:** what does it mean, precisely, to assign probabilities to events, and which rules follow without further assumptions?

## Where it sits
- Before: [[Set Operations]] gives the language of events. This lecture adds the axioms of a probability and the first two rules derived from them. Next: conditional probability (not yet written).

## Key ideas

```mermaid
flowchart LR
  A[Events as sets] -->|measured by| B[Three axioms]
  B -->|imply| C[Inclusion-exclusion]
  B -->|imply| D[Complement rule]
  D -->|used as| E[Complement counting]
```

1. Events are subsets of the sample space: [[Set Operations]]
2. A probability is a function on events obeying three axioms: [[Probability Measure]]
3. Overlaps are counted once: [[Inclusion-Exclusion]]
4. "At least one" is easiest through its complement: [[Complement Counting]]

## Every idea in words

- **[[Probability Measure]]** (know it): a rule that gives every event a number for how likely it is, never negative, with the whole sample space getting 1 and separate events adding up. For a fair die, $P(\{1, 2\}) = 2/6$.
- **[[Inclusion-Exclusion]]** (know it): the chance that at least one of two events happens is the sum of their chances, less the overlap, which the sum counted twice: $P(A \cup B) = P(A) + P(B) - P(A \cap B)$. With $1/2$, $1/3$ and overlap $1/6$ it gives $2/3$.
- **[[Complement Counting]]** (know it): when "at least one" has many cases, find the chance that none happens and take it from one. At least one six in two rolls of a die: $1 - (5/6)^2 = 11/36$.

## Why it matters
- This example course has no Exam Profile, so there is no exam style to describe. In most courses, axiom-based derivations like these are classic bookwork.

## Before you start
1. (generated) For $A = \{1, 2\}$ and $B = \{2, 3\}$ in $\Omega = \{1, \dots, 6\}$, what are $A \cup B$, $A \cap B$ and $B \setminus A$? [[Set Operations]]
2. (generated) Which of these pairs are disjoint: $\{1\}$ and $\{2, 3\}$, or $\{1, 2\}$ and $\{2\}$? [[Set Operations]]
