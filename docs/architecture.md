# V3.1.1 architecture

[Policy and decision order](MISSING_ONLY_IMPLEMENTATION_REPORT.md) · [Runtime](V3_1_GPU_BENCHMARK.md) · [V3.1.1 patch report](V3_1_1_PATCH_REPORT.md)

## Data flow

```mermaid
flowchart LR
    A[Uploaded images] --> B[YOLO predictions]
    B --> C[Class counts]
    P[Approved minimums] --> D[Shortages per class]
    C --> D
    D --> E[Decision engine]
    B --> F[Circuit findings] --> E
    E --> G[(SQLite)] --> H[PDF / Excel / CSV / JSON]
```

## Responsibilities

```mermaid
classDiagram
    ModelManager --> YOLO
    InventoryChecker : compare()
    DecisionEngine : evaluate_component_channel()
    DecisionEngine : evaluate_circuit_channel()
    DecisionEngine ..> InventoryChecker : uses comparison
    InspectionRepository ..> DecisionEngine : persists result
```

## Operator actions

```mermaid
flowchart LR
    User --> Manual[Define manual minimums] --> Approval
    User --> Golden[Review golden detections] --> Approval
    User --> Inspect[Inspect components or circuits]
    User --> Confirm[Confirm combined image pair]
    User --> Reports[Export saved inspection]
```

## Component verification status priority (V3.1.1)

```mermaid
flowchart TD
    S0{Included?} -->|No| E[EXCLUDED]
    S0 -->|Yes| S1{Quantity set?}
    S1 -->|Blank| U[UNCONFIGURED]
    S1 -->|0| NM[NO MINIMUM]
    S1 -->|Positive| S2{Detected < Expected?}
    S2 -->|Yes| M[MISSING]
    S2 -->|No| RM[REQUIREMENT MET]
```

## Component decision after successful inference

```mermaid
flowchart TD
    A{Approved reference?} -->|No| B[Detection only]
    A -->|Yes| C{Valid positive requirements?}
    C -->|No| D[Incomplete]
    C -->|Yes| E{Any class below minimum?}
    E -->|Yes| F[Review required]
    E -->|No| G[Pass]
```

## Combined inspection

```mermaid
sequenceDiagram
    Operator->>UI: Upload images and set correspondence
    UI->>Models: Predict with requested device
    Models-->>UI: Detections and runtime per channel
    UI->>Decision: Comparison, circuit findings and confirmation
    Decision-->>UI: Independent and overall statuses
    UI->>SQLite: Store snapshot and policy in transaction
```

## Logical records

```mermaid
erDiagram
    PROFILE ||--o{ REQUIREMENT : configures
    PROFILE o|--o{ INSPECTION : references
    INSPECTION ||--o{ COMPARISON : snapshots
    INSPECTION ||--o{ DETECTION : records
    INSPECTION {
        string verification_policy
        string runtime_json
        string overall_status
    }
```

## Streamlit pages

```mermaid
flowchart LR
    Sidebar --> Dashboard
    Sidebar --> P[PCB Profiles]
    Sidebar --> N[New Inspection]
    Sidebar --> H[Inspection History]
    Sidebar --> Analytics
    Sidebar --> Reports
    Sidebar --> Settings
```

