# Rebuilding the Excel workbooks

The two workbooks in `excel/` are built by these scripts from the demo games in `sample_data/`. You only need this if
you change a formula or a layout; normally just open the files in `excel/`.

```
python tools/build_dashboard.py excel/ERPsim_LogSust_TeamC_Dashboard.xlsx
python tools/build_breach.py excel/ERPsim_LogSust_DataBreach_Competitors.xlsx
```

Excel recalculates every formula when it opens a rebuilt file (it may take a few seconds the first time).
`xlcommon.py` holds the shared styles, the column Map and the grey landing sheets.
