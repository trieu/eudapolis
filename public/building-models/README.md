# building-models

Building geometry is implemented by classes under `models/`, one per building type or
catalog category, rather than a large renderer function in `mapview.js`.

**Add a building**
1. Subclass `BuildingModel`, set `static types = ["my_type"]` (or `static categories = [...]`), implement `build(ctx)`:
   `const { add, mat, accent, palette: { stone, dark } } = ctx;` then `add(name, shape, [x,y,z], [sx,sy,sz], material, [rx,ry,rz]?)`.
2. Add the class to the list in `registry.js`. Exact `type` wins over `category`; unknown categories fall back to `CatalogModel`.
3. Variants of one category go in a `static variants = { type: "methodName" }` table, see `models/catalog.js` and `models/worship.js`.
Each category's geometry stays in its own model file; catalog types are registered in `registry.js`.
Stadium uses an upper-left 2×2 anchor; Port reserves two shore cells and the two corresponding river cells beside its anchor. Keep browser footprints in `footprints.js` and mirror occupied-cell rules in backend validation.

**Add the class to the imports and registration list in `registry.js`.** Exact type wins over category;
unknown categories fall back to `CatalogModel`. Keep the model's geometry and type dispatch in its
own file under `models/`, and share repeated geometry through model methods.

**Rendering** lives in `BuildingRenderer.js` (diff + batching) and `BuildingMarkerLayer.js` (HTML chips).
Options: `new BuildingRenderer(view, { batching: true, batchChunkTiles: 5 })`.

**Tests**: `node --test tests/test_mapview.cjs` covers catalog geometry, category variants, map interaction,
and renderer behavior.
