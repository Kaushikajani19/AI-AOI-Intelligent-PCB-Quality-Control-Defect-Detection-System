# Component verification

## V3.1.0 minimum quantities

Use a manual inventory or detect a known-good golden image, correct its counts and confirm approval. At least one included positive integer is required. Blank, excluded and zero rows impose no minimum. For each required class, suspected missing = max(expected - detected, 0). Ten required resistors and eight detected leave two suspected missing even if another class exceeds its minimum. All detections remain visible. Higher counts alone have no verdict effect because the approved quantities specify lower bounds. Spurious detections could otherwise cause unnecessary reviews and can still mask a shortage.

The system cannot guarantee exact component inventory equality.

The system cannot identify the physical location of a missing component using count-based verification.

YOLO false negatives can produce suspected missing findings.

The current model's validation metrics are not independent real-world verification results.

Extra component detection and position-based verification are future enhancements.

## Decision priority

CH-01 starts READY. Invalid input or inference failure gives ERROR. A missing required input or unusable approved inventory gives INCOMPLETE. Successful inference without approval gives DETECTION ONLY. With a valid approved reference, any shortfall gives REVIEW REQUIRED, including a successful empty prediction. Otherwise CH-01 passes. CH-02 rejects detected defects and passes a successful clear prediction.

Combined checks run in this order. Each channel retains its own outcome.

|First applicable condition|Overall|
|---|---|
|Neither started|READY|
|Both errors or one error with the other absent|ERROR|
|Pair unconfirmed|INCOMPLETE|
|Confirmed circuit defect, including when CH-01 failed|FAIL|
|Any required channel absent, incomplete or errored|INCOMPLETE|
|CH-02 passes and CH-01 requires review|REVIEW REQUIRED|
|CH-02 passes and CH-01 has no approval|DETECTION ONLY|
|Both explicitly pass|PASS|
|Other states|INCOMPLETE|

Changing either image clears pair confirmation. Confirmation is an operator assertion. The application cannot establish physical identity.

## Compatibility

The former extra_checker.py and its callers were removed. InventoryChecker retains raw counts and computes shortages independently. DecisionEngine checks the row and summary quantities before accepting a comparison. Approval is checked in the interface and repository. A changed golden image, model, threshold or edited inventory requires renewed review.

Fresh tables omit obsolete fields. Existing tables keep their historical values. Schema initialization adds nullable verification_policy and runtime_json when absent. New writes stamp V3.1 minimum quantities. A missing historical policy displays as Legacy - policy unrecorded. Historical exports retain the stored verdict and explanation. Analytics include historical decisions with legacy context. Never infer model accuracy from a pass rate.

Run initialization against a copy first when deploying. Retain the original SQLite file and associated evidence. Restoring a pre-upgrade copy would discard subsequent writes. The automated migration tests use temporary databases only.
