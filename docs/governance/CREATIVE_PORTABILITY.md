# Creative portability — organization interoperability proposal

Status: candidate, subject to constitutional review. Authority effect: none.
Companion to [Interoperability](INTEROPERABILITY.md); does not amend the concept registry, repository classifications, rulesets, or frozen contracts.

## Principle

Creative portability preserves a human's ability to leave a tool, resume and recompose work, and choose what changes. Identity, ownership, custody, capability, evidence, and authority remain distinct. A conversion that parses but loses meaningful authored choices is not a portability success.

## Standards by responsibility

| Need | Preferred standards / strategy | Limits and verification |
| --- | --- | --- |
| Editable 3D scene, references, variants, layers | OpenUSD (USD/USDA/USDC/USDZ when suitable); retain native sources | USD package or scene is not proof of dependency closure, faithful rendering, or identical execution |
| Compact 3D runtime publication | Khronos glTF 2.0 / GLB | Validate core and extension versions, target support, external files, coordinates, rigs, materials, timing |
| Portable interactive graph | KHR_interactivity where independently supported; explicit behavior adapter otherwise | Graph is untrusted data; extension availability is not engine support, permission, or character consent |
| Material interchange | MaterialX / OpenPBR; glTF PBR and supported extensions | Render comparison and fallback/loss record |
| Capture / spatial appearance | KHR_gaussian_splatting or independently validated alternatives | Do not assume maturity or support; pin specification and runtime versions |
| Timeline/editorial | OpenTimelineIO | Media, effects and timeline semantics need separate evidence |
| Color, images, volume | OpenColorIO, OpenEXR, OpenVDB | Pin config, color space, transfer, resolution and volume adapters as applicable |
| XR interfaces | OpenXR, WebXR | Runtime APIs, not scene archival formats; platform compatibility and safety separate |
| Provenance | C2PA where suitable, plus existing immutable Quirk source/receipt bindings | An assertion or signature is not independent license verification |

Sources: https://openusd.org/ ; https://registry.khronos.org/glTF/ ; https://github.com/KhronosGroup/glTF ; https://materialx.org/ ; https://academysoftwarefoundation.github.io/OpenPBR/ ; https://opentimelineio.readthedocs.io/ ; https://opencolorio.org/ ; https://openexr.com/ ; https://www.openvdb.org/ ; https://www.khronos.org/openxr/ ; https://immersive-web.github.io/webxr/ ; https://c2pa.org/ . These are starting specifications, not a claim that every implementation supports every feature.

## Owner-before-path rollout

- Organization: this candidate practice and existing evidence/decision governance. No new constitutional concept or repository.
- Quirk Core: candidate cross-system invariants; frozen v0.2 untouched.
- Quirk OS: inspectable package schema, reference integrity validator and adversarial evals ([candidate implementation PR #160](https://github.com/Quirk-Systems/quirk-os/pull/160)); keep artifact, asset, media derivative and source-binding objects separate.
- Quirk: authoring, native source, protected choices and synthetic experiments; reusable authoring skill in existing catalog, not a separate plugin. Domain repositories own their own content and adapters.
- project-scaffold: opt-in setup guidance and candidate review checklist; no mandatory dependency or new default execution.
- Domain destinations: only integrate when a verified need, owner boundary, adapter, rights and target tests exist. Do not classify or activate a repository by name alone.

## Lifecycle

1. Scope: identify owner, source revision, target runtimes, exact transformations, original protected choices, rights and permitted effects.
2. Author: retain native source; inventory external dependencies; record tool/format/extension versions and canonical identity. Select USD and glTF only where appropriate.
3. Transform: operate on a disposable copy in a bounded adapter; preserve source. Record configuration, exact input/output digests, errors and deterministic replay parameters.
4. Inspect: validate package structure and bytes; run format-specific conformance and dependency closure; sandbox untrusted parsers/graphs. Never execute imported behavior automatically.
5. Compare: separately assess asset, composition, behavior, expression, intent and production capability. Record preserved, lost, unverified and justified not-applicable dimensions. Check complete protected-choice set against an immutable source baseline. A protected choice lost, missing or unverifiable is a hold.
6. Independently review: resolve evidence locators to immutable bytes; test runtime and independent resumption. Nonprotected loss needs explicit disposition. A passing file validator is insufficient.
7. Human Gate: approve the exact proposed effect and revision separately; do not infer permission from valid assets, rights labels, signatures, capability access or silence.
8. Release and maintain: versioned derivative and receipt, rollback to prior native source, re-run upon converter/engine/extension/schema changes. Never rewrite historic receipts.

## Adoption gates

QCP-001 uses an original synthetic character before any third-party character. 11/11 authored scenarios, zero unresolved protected-choice loss, resolved evidence and independent cross-engine comparison precede a candidate admission decision. A failed deliberate-loss fixture is useful evidence, not a failed project. All standards, adapters, format upgrades and engine support must be evaluated at the target level. No broad portfolio deployment, new plugin, vendor adoption or canonical registry change is requested by this proposal.
