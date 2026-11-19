# Lineage overview

The lineage traces each served metric through the same five stages: tracked raw feed, ETL validation and quarantine, DuckDB warehouse, governed metric SQL, and the published Streamlit page. The full key-column map is in [`lineage.json`](../../lineage/lineage.json). The API serves the reviewed company aggregates from `public_data/`; it does not query private warehouse files on Render.

```mermaid
flowchart LR
  Raw[Tracked CSV feeds] --> ETL[ETL schema checks, validation, quarantine]
  ETL --> WH[DuckDB warehouse tables]
  WH --> SQL[Governed M01, M03, M09, M13, M18 SQL]
  SQL --> Pub[Approved company aggregates in public_data]
  Pub --> App[Streamlit workforce, attrition, payroll and attendance pages]
  Pub --> API[FastAPI metrics endpoints]
```

PNG and SVG diagrams could not be rendered because Mermaid CLI is not installed in this environment. GitHub renders the Mermaid blocks in these Markdown files. The Streamlit page uses Graphviz charts from the same metric list.
