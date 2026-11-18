# Document sources

Generates `../SMMCI_Senior_Project_Final_Document_v7.docx`.

```bash
cd documentation/source
python3 -m venv .venv && .venv/bin/pip install matplotlib   # once
npm install docx@9.5.1                                      # once
.venv/bin/python diagrams.py                                # draws figs/*.png
node build_doc.js ../SMMCI_Senior_Project_Final_Document_v7.docx
```
