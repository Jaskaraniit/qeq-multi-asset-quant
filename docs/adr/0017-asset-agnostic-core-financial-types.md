# ADR-0017: Asset-agnostic core financial types

| Field | Value |
|---|---|
| Status | Proposed (pending owner decision) |
| Date | 2026-12-19 |
| Deciders | Owner (Jaskaran Singh) |
| Related | SYSTEM_ARCHITECTURE §8.1; DATA_ARCHITECTURE §4.3; PORTFOLIO_ENGINE_SPEC §8; ADR-0008, ADR-0014 |

## Context

QEQ starts with equities and ETFs but must later support futures, FX, digital assets and options. The review (finding 9) asked for confirmation that the core types are not equity-specific. It found equity assumptions in v0.1.0: position sizing as $w \cdot NAV/(P m X)$ for every class, positions always booked at cost, unspecified quantity and price units, and borrow-based short selling everywhere.

## Decision

- Define `Currency` (with precision), `Money`, `FxRate`, `Quantity` (with unit and increment), `Price` (with quote convention), `ContractSpec`, `SettlementSpec`, `ExposureBasis` and a `MarginModel` port in the kernel, from P1.
- Asset-class modules supply exposure, quantity-for-exposure, order notional, ledger carrying basis, settlement and valuation postings, lifecycle events, short-sale rules, margin model and risk factors.
- Engines never compute these with class-specific formulas.
- P1 tests the types with synthetic multi-asset specifications. The modules themselves keep their roadmap phases (P11, P12).

## Alternatives considered

- Define types per asset class when each phase arrives. Rejected: equity-shaped types would leak into every engine and need a costly refactor later.
- Implement all asset modules in P1. Rejected: it moves scope forward and contradicts the staged roadmap.

## Consequences

+ Later asset classes are additions behind existing interfaces, not rewrites.
+ No phase is moved forward.
− Slightly more abstraction in P1 than equities alone require.

## Amendment (2026-12-21): interface split, decision P1-D12

Decision P1-D12 was **decided by the implementer under the owner's delegation** of 2026-12-21; the owner has not reviewed it. It splits the single asset-class module interface of SYSTEM_ARCHITECTURE section 8.1 into small protocols.
- **Defined in Phase 1** (`qeq.assets.base`, P1-I10):
  - `ExposureModel`: `exposure`, `quantity_for_exposure` and `order_notional`;
  - `ContractValidation`: `check_quantity` and `check_price`;
  - `ShortSaleRule`: `may_short`, where unknown borrow availability means "no".
- **Defined later, by the phases that need them:** `LedgerPosting`, `LifecycleEvents`, `MarginModel` and `RiskFactorModel`.
- **Margin.** `ContractSpec` carries only a `margin_model_id`.

No method or capability of SYSTEM_ARCHITECTURE section 8.1 is removed; the later ones are deferred to the phases that own their types.
