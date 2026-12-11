# 0021. Plans do not depend on the order of their inputs

- Status: Accepted
- Date: 2026-12-10

Ships in `ENGINE_VERSION` 0.4.0, together with ADRs 0022 and 0023.

## Context
ADR 0020 found that the same inputs, listed in a different order, give a different plan: goal
projections come out in the order of `FinancialState.goals`. The money is the same, but the
plan differs. Stored projections record their `position`, and the app shows them in that
order. Today the order comes from the backend's loader (priority, then name, then id). Bank
connections and auto-detection will add more ways to build a state, and none of them should be
able to change a plan by listing things differently.

I checked every place the planner reads a collection. Projections are the only output whose
order follows the input order:

| Input | How the planner orders it today | Depends on input order? |
|---|---|---|
| Bills | priority, next due date, id | No |
| Essentials | id | No |
| Debts | next due date, id | No |
| Goals with a deadline | priority, deadline, id | No |
| Goals sharing the leftover money | priority, id | No |
| Goal projections | **input order** | **Yes** |
| Income sources | the primary source by amount, then id; paydays by date, then id | No |
| Reserves, payments | summed, or matched by date | No |

## Decision
1. **One canonical order for goals: priority, then deadline (no deadline last), then id.**
   It is defined once in the engine (`goal_order`) and used wherever goals are ordered:
   - goals with a deadline: unchanged, because it is already their order;
   - goal projections: now in this order instead of the input order;
   - the goals that share the leftover money: they were ordered by priority then id, and now
     also by deadline in between. Goals of equal priority split that money evenly, so the only
     effect is which goal gets the odd cent (Milestone 4A, surprise #4). **The cent still goes
     to the last goal in the order.** That is the last id unless a priority group mixes goals
     with no deadline and goals whose deadline has passed: the cent then goes to the last
     no-deadline goal, which sorts last. **Accepted:** one goal order everywhere, with this
     rare difference in mixed priority groups. Keeping id order for the leftover split alone
     would mean two goal orders in one engine.
2. **A property test pins the rule.** For any state, shuffling every input collection (income
   sources, bills, essentials, debts, goals, reserves, payments) gives an identical
   `PlanResult` and identical explanations.
3. **The backend keeps its loader order and the snapshot keeps the order it was given**
   (ADR 0020). Neither matters to the output any more, and the snapshot still records exactly
   what the engine received.

## Consequences
- The same inputs always give the same plan, however they are listed.
- ADR 0020's consequence "the order dependency stays" is resolved by this ADR.
- Golden scenarios: projection order already matches this order in all eleven, so this ADR
  alone changes none of them. A new scenario, `14_shuffled_inputs`, is scenario 10 with every
  list reversed. Its expected output must be identical to scenario 10's.
