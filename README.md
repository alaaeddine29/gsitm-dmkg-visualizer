# G-SITM Dynamic Museum Knowledge Graph Visualizer

A research proof of concept for representing, visualizing, and querying **Dynamic Museum Knowledge Graphs (DMKGs)** using the Graph-based Semantic Indoor Trajectory Model (G-SITM).

The prototype integrates indoor spaces, cultural heritage Points of Interest (POIs), visitor trajectories, and evolving museum configurations. It combines an interactive Dash visualizer with an RDF export and executable SPARQL competency questions.

> **Research scope:** The National Archaeological Museum of Athens serves as the museum case study. The visitor trajectories and dynamic events are synthetic, controlled validation cases, not historical events or empirical measurements of visitor behavior.

## 1. Representation model

The prototype instantiates three dimensions: spatial entities and connectivity (`D_space`), cultural heritage POIs and semantic relations (`D_poi`), and moving objects (`D_mo`). Cross-dimensional relations connect these dimensions. The model also defines a context dimension (`D_context`), which is not instantiated in this proof of concept.

| Node type | Role |
|---|---|
| `V_base` | Persistent entity identity (room, artwork, visitor, exhibition) |
| `V_seq` | Temporally ordered state or observation |
| `V_diff` | Localized differential update, such as a temporary closure |

| Edge type | Role | Examples |
|---|---|---|
| `E_rel` | Structural or semantic relation | `connected_to`, `InstanceOf`, `part_of` |
| `E_cross` | Cross-dimensional relation | `located_in`, `displayed_in`, `observed` |
| `E_evol` | Evolution between sequential states | `evolves_to` |
| `E_diff` | Association with a differential update | `records` |

Museum states and effective relations use half-open validity intervals `[start, end)`: a fact is valid at time `t` when `start <= t < end`. The visualizer distinguishes the valid museum configuration at `t` from the cumulative visitor trajectory history up to `t`.

## 2. Controlled scenarios

Each scenario extends the same baseline independently. Scenario-specific visitor fixtures are isolated from the other configurations.

| Scenario | Temporal configuration | Mechanism |
|---|---|---|
| Artwork relocation | P1 in R3 from 09:00 to 12:00, then R7 from 12:00 to 16:00 | Persistent identity, successive states and temporal location |
| Temporary room closure | R5 closed during [12:00, 14:00) | Localized update and temporary removal of incident navigation relations |
| Temporary exhibition | E1 hosted in R8 during [13:00, 15:00), with P4, P5 and P6 | Temporary exhibition membership and display locations |

The baseline also contains a controlled closure of R14 during [11:00, 12:00). It remains part of each scenario configuration. At the end of a closure, the affected connectivity is restored; at the end of the temporary exhibition, the original POI locations are restored. No location for P1 outside its declared relocation window is inferred by that scenario.

Eight additional deterministic visitor fixtures (V4–V11) provide positive and negative cases around the controlled events. Five inconsistent synthetic observation annotations were removed from the original baseline. The exclusions and fixture definitions are documented in `data/validation/`.

## 3. Installation and use

Clone the repository (the revised prototype is on the default `main` branch):

```bash
git clone https://github.com/alaaeddine29/gsitm-dmkg-visualizer.git
cd gsitm-dmkg-visualizer
python -m venv .venv
```

Activate the virtual environment on Windows PowerShell:

```powershell
.venv\Scripts\Activate.ps1
```

Or on Linux/macOS:

```bash
source .venv/bin/activate
```

Install the dependencies using a Python version compatible with `requirements.txt`:

```bash
python -m pip install -r requirements.txt
```

The application uses Dash, Plotly, pandas, Pillow and RDFLib. The reported SPARQL validation was executed with RDFLib 7.6.0.

### Interactive visualizer

```bash
python app.py
```

Open <http://127.0.0.1:8050/> (or the address printed in the terminal).

Select a scenario, graph dimensions, node and relation types, and a temporal visualization mode:

- **Show all temporal states:** explore the complete temporal representation.
- **Selected-time reconstruction:** inspect the valid museum configuration and cumulative visitor history at a selected time.

For example, select the room closure scenario and compare 11:30, 13:00 and 14:00 to inspect R5 before, during and after its closure.

## 4. RDF and SPARQL representation

The RDF exporter reuses the operational scenario data and temporal reconstruction functions of the visualizer. It distinguishes:

- `dmkg:StoredEdge`: reified historical/source edge records, not unconditional RDF facts;
- `dmkg:EffectiveFact`: derived, temporally qualified facts used for executable queries.

Validity intervals use OWL-Time constructs and numeric positions in a synthetic day. The `dmkg:startMinute` and `dmkg:endMinute` properties mirror these positions for SPARQL filtering. Half-open validity is enforced by query filters, not entailed by OWL-Time itself. Effective museum facts are exported for the declared demonstration window `[09:00, 16:00)` (540 to 960 minutes since midnight).

The vocabulary is defined in `ontology/dmkg.ttl`. Its namespace is provisional; the use of OWL-Time does not imply formal conformance to CIDOC CRM or IndoorGML.

Each configuration is exported as an independent Turtle graph and as a separate named graph in `results/rdf/dmkg.trig`. The TriG dataset also includes the ontology in a separate named graph. Resource IRIs are scoped to scenarios; shared `dmkg:id` values identify corresponding source entities. Queries should target an individual scenario graph rather than the union of alternative configurations.

## 5. Executable validation

From the repository root, with the virtual environment activated, run:

```bash
python scripts/test_validation_integration.py
python scripts/export_rdf.py
python scripts/run_competency_questions.py
```

The first command checks scenario isolation, identity direction, observation consistency, rendering and baseline immutability. The second regenerates the RDF graphs and verifies serialization and record counts. The third executes the six competency questions, checks expected results and writes the result tables and JSON report.

The scenario fixtures are already included. To regenerate them, optionally run `python scripts/build_validation_trajectories.py` before the three validation commands. This is not required for normal use; the released baseline is already cleaned. The generator's `--apply-baseline-cleanup` option is intended for the original uncorrected baseline, not a required installation step.

### Competency questions

| Query | Competency question | Default scenario |
|---|---|---|
| CQ1 | Which cultural objects were displayed in a given room during a specified interval? | Artwork relocation |
| CQ2 | Which visitor trajectories occurred in the previous and new locations of a relocated artwork? | Artwork relocation |
| CQ3 | Which rooms and connectivity relations were inaccessible during a specified interval? | Room closure |
| CQ4 | Which trajectories in the closed room or its one-hop neighborhood have recorded entry or no recorded entry into the room during closure? | Room closure |
| CQ5 | Which temporary exhibitions and POIs were active during a visitor trajectory? | Temporary exhibition |
| CQ6 | How did the valid museum configuration differ before and after a dynamic event? | Temporary exhibition (also tested on relocation and closure) |

The six SPARQL 1.1 SELECT query templates are available in `queries/CQ1.rq` through `queries/CQ6.rq`. Their `VALUES` clauses specify the parameters. The runner also generates the parameterized queries for the individual test cases.

### Validated results

| Configuration | Stored nodes | Stored edges | Effective facts | RDF triples | Visitors |
|---|---:|---:|---:|---:|---:|
| Baseline | 92 | 129 | 106 | 3,901 | 3 |
| Artwork relocation | 100 | 145 | 112 | 4,326 | 5 |
| Room closure | 103 | 146 | 114 | 4,429 | 6 |
| Temporary exhibition | 103 | 155 | 123 | 4,761 | 6 |

Counts are per independent configuration. RDF triple counts include the representation overhead and must not be interpreted as DMKG edge counts.

**Functional validation: 20/20 test cases passed (RDFLib 7.6.0).**

| Query | Passed | Representative result |
|---|---:|---|
| CQ1 | 4/4 | P1 in R3 during [09:00, 12:00), then P1 and P7 in R7 during [12:00, 16:00) |
| CQ2 | 1/1 | V4 in R3 at [11:30, 11:35); V5 in R7 at [12:20, 12:25) |
| CQ3 | 3/3 | R5 and its incident navigation edge E45 inaccessible during [12:00, 14:00) |
| CQ4 | 2/2 | V7 has no recorded entry into R5 during the closure |
| CQ5 | 4/4 | E1 and its three member POIs (P4, P5, P6) active during V10's visit |
| CQ6 | 6/6 | Exhibition activation produces six added and two removed facts; deactivation reverses them |

CQ6 also detects the simultaneous reopening of R14 at 12:00. Its results are cross-checked against an independent Python set comparison of effective museum facts at the two query instants.

### Generated artifacts

- `results/rdf/*.ttl`: one RDF graph per configuration.
- `results/rdf/dmkg.trig`: named-graph dataset with the ontology.
- `results/rdf/statistics.json`: graph inventory and counts.
- `results/sparql/*.csv`: query answers, including empty negative cases.
- `results/sparql/competency_questions_results.json`: expected-result validation report and diagnostic elapsed times.
- `results/sparql/*.rq`: instantiated test queries, regenerated locally by the runner.

## 6. Repository organization

```text
gsitm-dmkg-visualizer/
|-- app.py
|-- README.md
|-- requirements.txt
|-- .gitignore
|-- assets/
|   `-- museum_plan.png
|-- data/
|   |-- spatial, POI, moving-object and differential CSV files
|   |-- cross_edges.csv
|   |-- scenarios/
|   `-- validation/
|-- docs/
|   `-- figures/             # Supplementary figures S1–S5
|-- ontology/
|   `-- dmkg.ttl
|-- queries/
|   `-- CQ1.rq ... CQ6.rq
|-- scripts/
|   |-- build_validation_trajectories.py
|   |-- test_validation_integration.py
|   |-- export_rdf.py
|   `-- run_competency_questions.py
`-- results/
    |-- rdf/
    `-- sparql/
```

The legacy `data/dynamic_nodes.csv` and `data/dynamic_edges.csv` files, if retained, are not required by the revised operational prototype. The scenario CSVs in `data/scenarios/` are the inputs for the three controlled dynamic events.

## 7. Supplementary figures

The five supplementary figures referenced in Appendix B of the manuscript are listed below. See the [supplementary figure documentation](docs/figures/README.md) for provenance and interpretation.

| Figure | Description |
|---|---|
| [S1](docs/figures/S1-museum-floor-plan.png) | Museum ground-floor plan |
| [S2](docs/figures/S2-spatial-dimension.png) | Spatial dimension |
| [S3](docs/figures/S3-poi-dimension.png) | Points of Interest dimension |
| [S4](docs/figures/S4-moving-object-dimension.png) | Moving-object dimension |
| [S5](docs/figures/S5-cross-dimensional-integration.png) | Cross-dimensional integration |

The supplementary illustrations should be interpreted according to their documented provenance; the graph counts and executable validation results in Section 5 are the quantitative reference for the revised prototype.

## 8. Scope and limitations

The validation demonstrates representational feasibility and expected query answers under the controlled test protocol. It does not establish general model correctness, scalability, storage efficiency, or predictive accuracy. The recorded execution times are diagnostic measurements, not a controlled performance benchmark.

Room presence is not evidence of visual attention. Synthetic `observed` annotations are illustrative and are not measurements of visitor engagement. CQ4 distinguishes recorded entry from no recorded entry among visitors with a state in the closed room or a one-hop neighboring room; it does not infer a complete physical route or causal avoidance. CQ5 establishes temporal overlap with an exhibition and its membership facts, not necessarily an encounter with an artwork.

## 9. Citation, authors and license

Please cite the associated paper when using this research artifact:

> Alaa Eddine Siouane, Claudia Marinica, Fabien Picarougne, Fabrice Guillet, and Georgios Papaioannou. *Dynamic Museum Knowledge Graphs: A Semantic and Temporal Representation of Evolving Museums and Visitor Trajectories.* Museum Big Data 2026 (MBD 2026).

Final proceedings metadata and a persistent publication link will be added when available.

**Alaa Eddine Siouane** — PhD Researcher, Nantes Université, LS2N, Polytech Nantes, France.

This demonstrator was developed as part of doctoral research on semantic indoor trajectories and dynamic museum environments.

A software license has not yet been specified. Public access to this repository does not by itself grant permission to reuse or redistribute its contents. The museum floor plan and external cultural heritage resources may be subject to separate rights; their redistribution permissions must be verified before release.
