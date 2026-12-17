# Vienna LTE/5G Coverage Analysis

A Python-based analysis pipeline and interactive Streamlit dashboard for exploring LTE (4G) and 5G measurements collected across Vienna, Austria. The project uses the **Vienna 4G/5G Drive-Test Dataset** published on Zenodo.

The main application is `Vienna_LTE_5G_FinalVersion.py`. It processes the source CSV and raster files, enriches measurements with inferred cell-site and environmental information, exports static charts and summary files to the local device, and launches an interactive dashboard.

## Dataset

**Vienna 4G/5G Drive-Test Dataset**

- Zenodo record: <https://zenodo.org/records/21372657>
- DOI: <https://doi.org/10.5281/zenodo.21372657>
- Dataset license: Creative Commons Attribution 4.0 International (CC BY 4.0)
- Published dataset archive listed on Zenodo: `Vienna-full-4G-5G-dataset-v1.0.5.zip`

The dataset contains georeferenced passive scanner measurements and active smartphone/user-equipment (UE) logs for LTE and 5G NR, inferred cell deployment information, and Vienna building/terrain model data. The dataset description notes that LTE scanner quality measurements use CINR, while other quality-ratio measurements are reported as SINR.

Please consult the Zenodo record and the documentation included in the downloaded archive for the authoritative dataset description, detailed column definitions, attribution requirements, and any dataset-specific caveats.

## What the application does

The script is designed to:

1. Load LTE and 5G cell information, smartphone measurements, and scanner measurements from CSV files.
2. Detect common CSV delimiters (comma, semicolon, or tab).
3. Convert geographic coordinates from WGS84 (EPSG:4326) to the Austrian projected coordinate system used by the script (EPSG:31287).
4. Match measurements to inferred cell sites using network identifiers and spatial distance.
5. Calculate distance to the matched site and angular offset from the site's antenna azimuth.
6. Sample the building/terrain raster layers at measurement locations and estimate the share of the path over built-up areas when the building raster is available.
7. Save processed datasets as Parquet files.
8. Export PNG charts and a Markdown/CSV briefing to the local `out` directory.
9. Launch an interactive Streamlit dashboard for filtering and comparing LTE/5G, phone/scanner, and mobile operators.

The application uses a 50-metre grid for spatial aggregation and defines weak coverage in the exported briefing as best RSRP below -110 dBm. The dashboard also lets the user adjust the weak-coverage threshold.

## Expected input files

The script searches recursively inside the project directory and its subdirectories for the following files. Keep the original filenames when extracting the dataset, unless you also update the corresponding names in the Python script.

### CSV files

| Expected filename | Purpose |
|---|---|
| `cell_info_final_lte.csv` | Inferred LTE cell/site information |
| `cell_info_final_5g.csv` | Inferred 5G cell/site information |
| `phone_data_lte.csv` | LTE smartphone/UE measurements |
| `phone_data_5g.csv` | 5G smartphone/UE measurements |
| `scanner_data_lte.csv` | LTE scanner measurements |
| `scanner_data_5g.csv` | 5G scanner measurements |

### Raster files

| Expected filename | Purpose |
|---|---|
| `bkm_complete_31287.tif` | Building/built-up-area raster used for background and path analysis |
| `glm_complete_31287.tif` | Additional environmental raster sampled by the analysis |

The raster files must be GeoTIFFs in the coordinate reference system expected by the script (EPSG:31287). The script currently expects both raster files to be present; it stops with a clear error if an expected input file cannot be found.

> **Important:** The filenames above are taken from the application's file-loading logic. If the downloaded archive uses different names or separates these files into different folders, inspect the archive's documentation and either rename/copy the relevant files or update the names in `process_data()` accordingly. Do not rename files blindly: verify that each file represents the expected data.

## Project structure

A simple arrangement is:

```text
project-folder/
├── Vienna_LTE_5G_FinalVersion.py
├── cell_info_final_lte.csv
├── cell_info_final_5g.csv
├── phone_data_lte.csv
├── phone_data_5g.csv
├── scanner_data_lte.csv
├── scanner_data_5g.csv
├── bkm_complete_31287.tif
├── glm_complete_31287.tif
└── out/                         # created automatically
    ├── measurements.parquet
    ├── cells_LTE.parquet
    ├── cells_5G.parquet
    ├── bkm_background.npz       # created during processing
    ├── briefing.md
    ├── briefing_summary.csv
    └── images/
        ├── LTE_phone/
        ├── LTE_scanner/
        ├── 5G_phone/
        ├── 5G_scanner/
        ├── LTE_comparison/
        └── 5G_comparison/
```

The input files may be placed in subfolders: the script searches recursively below the directory containing the Python file. Avoid keeping multiple competing copies of the same expected filename in the project tree, because the script selects the first match according to its search order.

## Requirements

Use a Python environment with the following packages:

- `numpy`
- `pandas`
- `pyarrow`
- `pyproj`
- `rasterio`
- `matplotlib`
- `plotly`
- `streamlit`

Install them with:

```bash
python -m pip install numpy pandas pyarrow pyproj rasterio matplotlib plotly streamlit
```

`rasterio` may require compatible binary dependencies on some systems. If installation fails, use a clean virtual environment and follow the installation instructions from the Rasterio documentation.

## Run the application

### 1. Download and prepare the dataset

1. Open the [Zenodo dataset record](https://zenodo.org/records/21372657).
2. Download `Vienna-full-4G-5G-dataset-v1.0.5.zip`.
3. Extract the archive.
4. Locate the six required CSV files and the two raster files listed above.
5. Place them in the project folder or in subfolders beneath it.
6. Keep the dataset's accompanying documentation and attribution information.

### 2. Set up Python

Create and activate a virtual environment if desired:

```bash
python -m venv .venv
```

On Windows:

```powershell
.venv\Scripts\activate
```

On macOS/Linux:

```bash
source .venv/bin/activate
```

Install the dependencies using the command in the Requirements section.

### 3. Run from PyCharm or a terminal

From PyCharm, open `Vienna_LTE_5G_FinalVersion.py` and run it using the configured Python interpreter.

Alternatively, from the project directory:

```bash
python Vienna_LTE_5G_FinalVersion.py
```

On the first run, the script processes the input files, creates the `out` directory, exports charts and briefing files, and starts the Streamlit dashboard. Streamlit will normally display a local URL in the terminal; open that URL in a browser if it does not open automatically.

### 4. Reprocess the source data

The script stores processed Parquet files in `out/` and reuses them on later runs. To force processing from the original CSV and raster inputs again, set:

```python
REPROCESS = True
```

near the top of `Vienna_LTE_5G_FinalVersion.py`, run the application, and then set it back to `False` if you want to reuse the generated Parquet files on subsequent runs.

## Dashboard features

The dashboard provides:

- LTE/5G technology selection.
- Smartphone/phone versus scanner measurement selection.
- Mobile-operator filtering.
- Adjustable weak-coverage threshold.
- KPI selection for RSRP, SINR/CINR, and phone download speed.
- Geographic coverage maps with inferred cell-site locations.
- Signal-strength distribution comparisons between operators.
- Signal-quality and download-throughput exploration.
- Signal versus distance to the serving/inferred site.
- Analysis of antenna direction, frequency or 5G beam index.
- Exploration of building-path share and the GLM raster where data are available.
- Phone-versus-scanner comparisons over common 50-metre grid cells.

Charts and maps are interactive. The dashboard includes zooming, panning, and legend filtering where supported by Plotly.

## Files generated on the local device

The application writes its generated files to `out/` beside the Python script.

| Output | Description |
|---|---|
| `out/measurements.parquet` | Combined, processed measurement records |
| `out/cells_LTE.parquet` | Processed LTE cell information |
| `out/cells_5G.parquet` | Processed 5G cell information |
| `out/bkm_background.npz` | Downsampled building background used in exported plots |
| `out/briefing.md` | Automatically generated summary of the analysis |
| `out/briefing_summary.csv` | Operator/technology/source summary metrics |
| `out/images/` | Exported PNG figures |

The PNG figures are grouped into folders by technology and measurement source:

- `LTE_phone`
- `LTE_scanner`
- `5G_phone`
- `5G_scanner`
- `LTE_comparison`
- `5G_comparison`

The exact number of charts depends on which variables and records are available in the input data. The script saves figures at 150 DPI.

## Notes on interpretation

- **RSRP** is used as the main signal-strength measure.
- **SINR/CINR** is used as a signal-quality measure. In this application, LTE scanner data are labelled as CINR in the dashboard/briefing context; other quality-ratio data are treated as SINR.
- For summary/export comparisons, the application selects the strongest RSRP record per measurement ID, operator, and source.
- Cell-site information is inferred deployment metadata and is available only for the subset represented in the dataset. Measurements without a successful cell match may not contribute to distance- or antenna-related analyses.
- The script excludes records without a usable operator value from the exported briefing and dashboard dataset.
- Raster-derived variables depend on the presence, extent, resolution, and coordinate reference system of the raster inputs.
- The 50-metre grid is an analytical aggregation choice in this implementation, not a claim about the measurement accuracy or radio-cell size.

Results should be interpreted in the context of the dataset's collection methodology, sampling coverage, inferred cell metadata, and documentation.

## Troubleshooting

**`<filename>.csv not found under ...`**

- Confirm that the file exists beneath the folder containing `Vienna_LTE_5G_FinalVersion.py`.
- Check spelling and capitalization.
- Check that the archive has been extracted and that the file has not been renamed.

**`bkm_complete_31287.tif not found` or `glm_complete_31287.tif not found`**

- Confirm that the required GeoTIFF is present in the project directory or a subfolder.
- Check the exact filename and coordinate reference system.
- Consult the dataset's city-model documentation before substituting a different raster.

**Parquet/Arrow errors**

- Install or update `pyarrow` in the same Python environment used to run the script.
- Make sure the project is not mixing packages from different Python interpreters.

**Streamlit does not start**

- Verify that `streamlit` is installed in the active environment.
- Run `python -m streamlit --version` to check the installation.
- Run the Python script from a terminal to see the full error output.

**No chart images are created**

- Check that processing completed and that `out/measurements.parquet` exists.
- Check the terminal for errors during chart export.
- Confirm that `matplotlib` is installed in the active environment.
- Confirm that the selected input data contain records and the variables required for the corresponding plots.

## Citation and attribution

If you use the dataset, please cite the dataset and follow the attribution and citation instructions on its Zenodo record:

> Wiedner, W. (Producer). *The Vienna 4G/5G Drive-Test Dataset*. Zenodo. https://doi.org/10.5281/zenodo.21372657

The Zenodo record also requests citation of the associated research paper. Consult its **Related works** section for the current paper reference.

The dataset record states that the measurement data, inferred deployment descriptors, and repository documentation are released under **Creative Commons Attribution 4.0 International (CC BY 4.0)**. The building and terrain model has its own attribution details in the archive's `city_model/README.md`; retain that attribution when using those files.

## License

This README describes how to run the analysis code; it does not replace the licenses of the source dataset or its individual components. Check the Zenodo record and included documentation for the applicable terms before redistributing source data or derived materials.

---

**Project:** Vienna LTE/5G Coverage Analysis  
**Main application:** `Vienna_LTE_5G_FinalVersion.py`  
**Dataset source:** [Zenodo — Vienna 4G/5G Drive-Test Dataset](https://zenodo.org/records/21372657)
