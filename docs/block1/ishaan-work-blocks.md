# Ishaan's Work Blocks

```mermaid
flowchart TD
    subgraph BLOCK1["1. Agree contracts"]
        direction LR
        A1["1A. Wall security<br/>Schema, test boundary,<br/>tools, breach evidence<br/>With Canh"]
        A2["1B. Run lifecycle<br/>Queue, retries, states,<br/>controls, budgets, stop criteria<br/>With Canh"]
        A3["1C. Roles and events<br/>Model/provider config, defender rule,<br/>state/event vocabulary"]
    end
    B["2. Build controller foundation<br/>State machine, configuration validation,<br/>budgets and human controls"]
    C["3. Connect model and defender roles<br/>Provider adapters, private defender coordinator,<br/>record genuine calls for all five roles"]
    D["4. Integrate adaptive lifecycle<br/>Verified breach → pause tested model →<br/>four assessments → targeted wall appended<br/>With Canh and Sabooha"]
    E["5. Connect backend to dashboard<br/>States, queue, timestamps and event IDs<br/>match backend events<br/>With Mariam"]
    F["6. End-to-end acceptance<br/>Check calls, lifecycle, controls, history<br/>Review the first genuine five-role run with Canh"]

    A1 --> B
    A2 --> B
    A3 --> B
    B --> C
    C --> D
    D --> E
    E --> F

    G["Security boundary and breach evidence<br/>owned by Canh"]
    H["Schemas, queue transitions and event store<br/>supported by Sabooha"]
    G -. "contract input" .-> A1
    G -. "run-control input" .-> A2
    G -. "verification input" .-> D
    H -. "integration" .-> D
    H -. "backend events" .-> E
```
