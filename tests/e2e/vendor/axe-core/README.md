# axe-core for the browser tests

Accessibility rules the browser tests run on each main page (`check_accessibility` in
`tests/e2e/conftest.py`, D122). Only the tests load it; it is never served by the app.

- File: `axe.min.js` from the npm package [axe-core](https://github.com/dequelabs/axe-core) 4.14.1,
  unchanged.
- Licence: MPL 2.0 (`LICENSE`); its own bundled parts are listed in `LICENSE-3RD-PARTY.txt`.
- Updating: download `https://registry.npmjs.org/axe-core/-/axe-core-<version>.tgz`, check it
  against the `integrity` value in `https://registry.npmjs.org/axe-core/<version>`, copy
  `package/axe.min.js`, `package/LICENSE` and `package/LICENSE-3RD-PARTY.txt` here, and update
  the version above and `AXE_SHA256` in `tests/e2e/conftest.py` (`sha256sum axe.min.js`).
