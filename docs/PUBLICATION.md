# Publication checklist — GitHub and QGIS

The public release is **0.1**, based on internal development build 0.10.0. The official repository is [Fkzo-Arctan/Unprocessing-Toolbox](https://github.com/Fkzo-Arctan/Unprocessing-Toolbox).

## Before publishing

- The repository and plugin package contain GNU GPL v3 license texts and a GPL-3.0-only notice, matching the existing GitHub repository license. Confirm the copyright attribution to ArcTan° and all asset redistribution rights; see [asset inventory](../unprocessing/ASSET_RIGHTS.md).
- The supplied metadata is installed unchanged, including version `0.1`, official repository URLs and `experimental=True`.
- Verify installation in QGIS 3.44 and 4.x, the integration suite and the interactive smoke tests described in the audit.
- Build the ZIP using `python scripts/build_plugin.py`. Create the GitHub pre-release for `v0.1` and attach `UNPROCESSING_0.1.zip`. Keep unpacked source in the Git repository; do not commit release ZIPs as the only source.
- Review the documentation screenshots before pushing. The source video and original map imagery must not be published inadvertently.

Official references: [QGIS publishing guidelines](https://plugins.qgis.org/docs/publish) · [GitHub wiki documentation](https://docs.github.com/en/communities/documenting-your-project-with-wikis/adding-or-editing-wiki-pages).

For the Wiki, use the separate Markdown bundle provided for version 0.1. Create an initial Wiki page in GitHub, clone the `.wiki.git` repository, copy the Markdown files to its root, commit and push. The Wiki repository is separate from the main code repository.
