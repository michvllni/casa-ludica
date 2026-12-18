# Barcode reader for the browser

Reads barcodes live from the phone camera on the "Add game" page (see `static/live-scan.js`).

- Files: `zxing-reader.js` is `dist/iife/reader/index.js` from the npm package
  [zxing-wasm](https://github.com/Sec-ant/zxing-wasm) 3.1.9, and `zxing_reader.wasm` is
  `dist/reader/zxing_reader.wasm` from it. Neither file is changed.
- The page tells the reader to load `zxing_reader.wasm` from here, never from a CDN.
- Licences: zxing-wasm's own code is MIT (`LICENSE-zxing-wasm.txt`). The reader inside it is
  [zxing-cpp](https://github.com/zxing-cpp/zxing-cpp), Apache 2.0 (`LICENSE-zxing-cpp.txt`). The
  server reads barcode photos with the same library.
- Updating: download `https://registry.npmjs.org/zxing-wasm/-/zxing-wasm-<version>.tgz`, check
  it against the `integrity` value in `https://registry.npmjs.org/zxing-wasm/<version>`, and copy
  the two files again.
