"""Verify each civic building resolves to distinct rendered geometry."""

import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.skipif(shutil.which("node") is None, reason="requires Node.js")
def test_civic_governance_buildings_have_unique_styles():
    with tempfile.TemporaryDirectory() as temporary_directory:
        temporary = Path(temporary_directory)
        building_model_source = (
            ROOT / "public/building-models/BuildingModel.js"
        ).read_text(encoding="utf-8").replace(
            '"./palette.js"',
            '"./palette.mjs"',
        )
        (temporary / "BuildingModel.mjs").write_text(
            building_model_source,
            encoding="utf-8",
        )
        (temporary / "palette.mjs").write_text(
            (ROOT / "public/building-models/palette.js").read_text(
                encoding="utf-8"
            ),
            encoding="utf-8",
        )
        catalog_source = (
            ROOT / "public/building-models/models/catalog.js"
        ).read_text(encoding="utf-8").replace(
            'from "../BuildingModel.js";',
            'from "./BuildingModel.mjs";',
        )
        catalog_path = temporary / "catalog.mjs"
        catalog_path.write_text(catalog_source, encoding="utf-8")
        script = f"""
import {{ CivicGovernanceModel }} from {catalog_path.as_uri()!r};
const model = new CivicGovernanceModel();
const palette = {{
  dark: "#222222", gold: "#aa8800", stone: "#aaaaaa",
  white: "#ffffff", red: "#cc0000", glass: "#00aacc", blue: "#0044aa",
}};
const signatures = Object.keys(CivicGovernanceModel.variants).map(type => {{
  const geometry = [];
  model.build({{
    type,
    accent: "#475569",
    palette,
    mat: (_key, hex) => hex,
    add: (_name, shape, position, size, material, rotation) =>
      geometry.push([shape, position, size, material, rotation ?? null]),
  }});
  if (geometry.length < 8) throw new Error(`${{type}} has too little detail`);
  return JSON.stringify(geometry);
}});
if (new Set(signatures).size !== Object.keys(CivicGovernanceModel.variants).length) {{
  throw new Error("Civic buildings share a rendered style");
}}
"""
        subprocess.run(
            ["node", "--input-type=module", "-e", script],
            check=True,
            cwd=ROOT,
            capture_output=True,
            text=True,
        )
