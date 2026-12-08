# Supplementary Figures — MBD 2026

Supplementary material for the paper **Dynamic Museum Knowledge Graphs: A Semantic and Temporal Representation of Evolving Museums and Visitor Trajectories**.

Alaa Eddine Siouane, Claudia Marinica, Fabien Picarougne, Fabrice Guillet, and Georgios Papaioannou.

The five supplementary figures (S1–S5) are referenced in Appendix B of the paper. They illustrate the museum case study and the instantiation of the spatial, point-of-interest (POI), and moving-object dimensions of the Dynamic Museum Knowledge Graph (DMKG).

## Figure index

| Figure | Description | File |
|---|---|---|
| S1 | Ground-floor plan of the National Archaeological Museum of Athens | [View figure](S1-museum-floor-plan.png) |
| S2 | Spatial dimension: indoor spaces and topological connectivity | [View figure](S2-spatial-dimension.png) |
| S3 | POI dimension: cultural entities and representative semantic relations | [View figure](S3-poi-dimension.png) |
| S4 | Moving-object dimension: persistent visitor identities and sequential trajectory observations | [View figure](S4-moving-object-dimension.png) |
| S5 | Cross-dimensional integration of spatial and POI entities | [View figure](S5-cross-dimensional-integration.png) |

Open the individual PNG files to inspect the illustrations at their available resolution.

## Interpretation and provenance

S1 is based on the [official museum brochure](https://www.namuseum.gr/wp-content/uploads/2022/03/nam-brochure-%CE%95%CE%9D-low.pdf#page=3).

S2–S5 are illustrative views from an earlier manuscript version, rather than graphs regenerated from the final validated dataset. In particular, S4 depicts 14 sequential observation symbols, whereas the validated baseline contains 12 sequential nodes and three persistent visitor identities. The figure is therefore an illustrative pre-validation example, not an exact visualization of the validated baseline.

The trajectories are synthetic, and the representative POI annotations are illustrative. They do not constitute empirical measurements of visitor behavior or authoritative collection assertions.

## Reproducibility

The final operational data, graph statistics, RDF exports, six SPARQL competency questions, and validation results are available in the main repository:

- [Project documentation](../../README.md)
- [Data and validation fixtures](../../data/)
- [RDF graphs and statistics](../../results/rdf/)
- [SPARQL queries](../../queries/)
- [Validation results](../../results/sparql/)

These artifacts, rather than the earlier illustrative figures, are the reference for the numerical results reported in the paper.