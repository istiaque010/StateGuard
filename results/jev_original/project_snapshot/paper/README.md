# Manuscript figures, tables, and algorithm

This folder holds the final set required by `docs/STATEGUARD_IEEE_FIGURE_TABLE_INSTRUCTIONS.md`: 7 figures, 7 tables and 1 algorithm. To regenerate everything from the result files:

```bash
python -X utf8 scripts/make_paper_artifacts.py
cd paper && pdflatex preview.tex && pdflatex preview.tex
```

`preview.pdf` shows the whole set in IEEE journal layout. `CHECKLIST.md` lists the state of every item (DONE, PROVISIONAL, DRAFT, PENDING).

## Figures (`figures/`)

| ID     | File                   | Content                                                     | Source              |
| :----: | ---------------------- | ----------------------------------------------------------- | ------------------- |
| Fig. 1 | `fig1_architecture`    | Overall architecture (two columns)                          | TikZ, `figures/src` |
| Fig. 2 | `fig2_dependency`      | Formal state dependency model, workspace policy, one file   | TikZ, `figures/src` |
| Fig. 3 | `fig3_incremental`     | Dependency-aware incremental verification, with C1-C6      | TikZ, `figures/src` |
| Fig. 4 | `fig4_recovery`        | Assurance-preserving recovery (sequence diagram)            | TikZ, `figures/src` |
| Fig. 5 | `fig5_scalability`     | Latency and invariant checks vs. policy size                | E13                 |
| Fig. 6 | `fig6_semantic`        | Reliability diagram and risk-coverage (provisional labels)  | E9 + labels         |
| Fig. 7 | `fig7_runtime`         | Component breakdown and end-to-end latency distribution     | E12                 |

The method diagrams are editable TikZ sources. The data figures are vector PDFs (PNG copies for slides) with embedded fonts, a validated colorblind-safe palette, and markers or line styles for grayscale print.

## Tables (`tables/`)

| ID        | File                  | Content                                         | Source               |
| :-------: | --------------------- | ----------------------------------------------- | -------------------- |
| Table I   | `tab1_related`        | Comparison with existing approaches             | `data/related_work.json` |
| Table II  | `tab2_workloads`      | Dataset and workload characteristics            | E1, E7, E8, E10, annotation package |
| Table III | `tab3_configs`        | Configurations and baselines                    | experiment design    |
| Table IV  | `tab4_semantic`       | Semantic assessment (provisional labels)        | E9 + labels          |
| Table V   | `tab5_correctness`    | Formal assurance correctness                    | E1, E2, E7, E8, E10  |
| Table VI  | `tab6_endtoend`       | End-to-end safety and recovery                  | E10, E11             |
| Table VII | `tab7_ablation`       | Component ablation (paired change)              | E10, E11, E12        |

Tables need `booktabs`. The related-work table cites `agentspec`, `veriguard`, `abc`, `agentc`, `pop` from `text/references.bib`.

## Algorithm and text

- `algorithm/alg1_runtime.tex`: Algorithm 1, matching `src/stateguard/guard.py`. Steps proposed but not implemented are marked with a dagger. Needs `algorithm` and `algpseudocode`.
- `text/related_work_positioning.tex`: the positioning paragraph that follows Table I.
- `text/references.bib`: entries for the compared approaches.

## Cross-references for the manuscript

| Section of the manuscript    | Cite                                              |
| ---------------------------- | ------------------------------------------------- |
| Related work                 | Table I, then the positioning paragraph           |
| Framework overview           | Fig. 1                                            |
| System model                 | Fig. 2                                            |
| Proposed framework           | Fig. 3, Fig. 4, Algorithm 1                       |
| Experimental methodology     | Table II, Table III                               |
| Results: verification        | Table V (correctness), Fig. 5 (scalability)       |
| Results: semantic assessment | Table IV, Fig. 6                                  |
| Results: end to end          | Table VI, Fig. 7, Table VII                       |

Number figures and tables by first reference in the final text. The IDs above follow that order for the section sequence shown.

## Non-duplication

Fig. 5 owns scalability curves; Table V owns correctness only. Fig. 6 owns calibration and risk-coverage; Table IV owns the aggregate metrics. Fig. 7 owns latency; Table VI reports no latency. Table VII reports paired changes relative to the full configuration, not the absolute values in Table VI.

The earlier figure set is in `superseded/` for traceability.
