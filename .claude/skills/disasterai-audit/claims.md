# README claims to verify

For each claim, find the code that does it, and mark it **True**, **Partly** or **False** with `file:line` evidence. Line numbers refer to `README.md` at commit `31efce1`; re-find them if the README has changed. When a claim is False, the fix is either to build it or to change the README so it says what the code does.

| # | README says (line) | How to verify |
|---|---|---|
| 1 | LSTM produces a risk heatmap so authorities can pre-position resources (8, 80, 91) | Does the app call a trained LSTM with real features? Check `zone_predictor.py` for random inputs and the model card's AUC. |
| 2 | Real satellite images are fetched from Planet Insights and Google Earth Engine and made into a 9-channel input (10, 67) | Do the fetchers run from the app? Do saved GeoTIFFs have a CRS and transform? Are the 9 channels real bands? |
| 3 | Crowdsourced posts are filtered by NLP and CLIP into verified severity signals (68, 94) | Is `nlp_filter` implemented? Is anything "verified"? Is the social layer called by the app? |
| 4 | U-Net (ResNet-50) and HRNet (W32) both do per-pixel damage classification (69) | Can the API load a trained checkpoint? Are the class names BRIGHT's (background, intact, damaged, destroyed)? |
| 5 | FastAPI serves outputs via REST, WebSocket and SSE (70, 115) | Route inventory: is there a WebSocket route? Does the SSE stream work? |
| 6 | Dashboard map with WebSocket-pushed damage overlays and a real-time alert feed (97, 171, 175) | Do the frontend's addresses exist in the route inventory? |
| 7 | Model serving with PyTorch and ONNX Runtime (108) | Does any API code import `onnxruntime`? |
| 8 | Routing with NetworkX (Dijkstra on the OSM road graph) (113, 142) | Is a road graph built and a shortest path computed? Are coordinates real? |
| 9 | 5-layer severity fusion (132) | Does the resolver combine sources, or take the first non-empty one? Can every layer return a value? |
| 10 | Text cleaning, NER and geocoding in `nlp_filter.py` (130) | Do those functions exist and run? |
| 11 | CLIP and OCR on social images (131) | Is it called anywhere? Has it been tested on labelled images? |
| 12 | Docker Compose with exactly two services runs the system (116) | Does `docker compose up` work on a clean clone (`.env.example`, mounts, file-name case)? |
| 13 | `losses.py`: Dice + CrossEntropy combined (146) | Is it used by training? |
| 14 | Preprocessed 256×256 tiles (180) | Does the config agree (it lists both 256 and 512)? |
| 15 | Reported scores: U-Net mIoU 0.4247, HRNet 0.4134 | Are they computed over a whole split with a confusion matrix, on the test set? Can one command reproduce them? |
