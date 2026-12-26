# Organ Manufacturing Science Brief

A static research site covering xenotransplantation, 3D bioprinting, and regenerative medicine.

The science brief in `briefs.json` contains editorial assessments. The separate research feed refreshes daily at 13:17 UTC using PubMed-indexed records via Europe PMC and preprints via bioRxiv. The feed uses topic matching and links to source records. An automated entry does not imply that a study was peer reviewed or selected for the science brief. If a feed source fails, the workflow preserves the previous feed.

## Preview

Run `python3 -m http.server 8000` and open `http://localhost:8000`.

## GitHub Pages

Choose **GitHub Actions** as the source in **Settings → Pages**, then run **Refresh and publish research feed** from the Actions tab to publish the first edition. GitHub schedules recurring workflows on the default branch.
