# WFMU Record Radar

An unofficial, album-oriented RSS generator for Manual Play. It is not affiliated with WFMU. It uses public playlist metadata, not audio or listener comments. No API key or paid hosting required for the default GitHub Pages workflow.

## Deploy once (GitHub Pages)

1. Download and unzip the project. Sign in at https://github.com/new and create a **public** repository named `wfmu-record-radar`. Initialize with a README if using the browser upload method.
2. Upload the extracted contents to the repository's `main` branch, including the hidden `.github/workflows/radar.yml` directory. Browser upload may omit hidden files: use GitHub's **Add file > Create new file** and enter `.github/workflows/radar.yml` as the filename, then paste the workflow content if necessary. The included `tests` folder is required. Alternatively from the extracted project run:

   ```sh
   git init -b main
   git add .
   git commit -m "Create WFMU Record Radar"
   git remote add origin https://github.com/YOUR-USERNAME/wfmu-record-radar.git
   git push -u origin main
   ```

   For this command-line route, create the repository empty rather than initializing a README.
3. Open the repository's **Settings > Pages**. Under Build and deployment, set Source to **GitHub Actions**. Save if prompted.
4. Open **Actions > Update WFMU Record Radar > Run workflow**. If the workflow failed on the initial push before Pages was enabled, rerun it. The first fetch may take several minutes because it walks all current show playlists, with a polite delay between requests.
5. Once the workflow is green, use its deployment link or visit `https://YOUR-USERNAME.github.io/wfmu-record-radar/`. Copy the master RSS address from the site into Manual Play's Add RSS feed feature. Test whether it identifies the releases. This URL is a pattern, not a live URL yet.

The scheduled workflow runs at minute 23 each hour, subject to GitHub scheduling delays and automatic inactivity policies. Your computer can be off. GitHub Pages and Actions are ordinarily free for public repositories within applicable limits. If scheduled workflows become disabled after repository inactivity, re-enable the workflow in Actions. The public site contains only public music metadata; do not add secrets or private newsletter contents to the repository.

## Feeds

- `wfmu-all.xml`: all identified album releases in the rolling seven-day playlist window, plus daily rotating official heavy-airplay and bin picks (up to 25 chart, 15 old-bin and 15 new-bin picks); repeated airplay gets priority in ordering.
- `wfmu-new.xml`: records with the DJ's explicit single-asterisk new marker, not an assumed release year.
- `wfmu-heavy.xml`: rotating official public chart picks plus albums with two or more recent playlist appearances. Official archived chart entries and computed recent appearances are explicitly distinguished.
- `wfmu-favorites.xml`: rotating selections from the archived New and Old Bins.

All four feeds are RSS 2.0 with stable release IDs, full item descriptions and individual HTML article pages, artist/album titles, tracks, show attribution, label/year where listed, Apple Music search links, and explicit album-art URLs when recognizable in the original playlist. No cover art is invented and no Apple Music match is claimed. Album titles are deduplicated using normalized artist + album. Some same-name releases or differently credited compilations may need manual review. Song-only rows without album metadata are excluded instead of making up an album. Not all DJs publish playlists, and some playlist formats may not be recognized.

## Official source caveats

- https://www.wfmu.org/recentarchives.php — includes main WFMU and the three alternate streams. The rolling window is based on the episode dates, not every broadcast that actually occurred.
- https://blogfiles.wfmu.org/BT/Airplay_Lists/ — public official Heavy Airplay archive and newsletter signup. The public index is not reliably current; known 2025 HTML issues are seeded. The script discovers linked recent HTML issues if available. For newer public newsletter archive URLs, add one per line in `extra-charts.txt`. It cannot automatically read private mail, nor parse PDF chart issues. Computed recent repeat-play counts are not official charts.
- https://www.wfmu.org/Playlists/Bins/ — historical New Bin lists, latest listed in 2009, and Old Bin last updated in 2008. Old Bin structured entries and New Bin review headings are parsed; inaccessible pages and unrecognized formats are skipped. The generator attempts up to eight unindexed New Bin pages each day. Archive recommendations are rotated, not presented as new releases.

## Troubleshooting / testing

The site links to `status.json`, which reports counts and fetch warnings. A complete fetch failure with no cached releases stops deployment rather than replacing the site with an empty feed. Cache state persists between ordinary Actions runs, but GitHub may evict it. If the app cannot process the large master feed, try `wfmu-favorites.xml` or `wfmu-heavy.xml` first. Manual Play's matching logic is proprietary and actual compatibility must be tested on your device.

Local commands (Python 3.10+):

```sh
pip install -r requirements.txt
python -m unittest discover -s tests -v
python radar.py --base https://YOUR-USERNAME.github.io/wfmu-record-radar
```

This package was tested with synthetic HTML fixtures based on the observed source structure, and the generated RSS was parsed as XML. Live HTTP testing and hosting were not possible in the creation environment. Inspect the first real workflow's status before relying on the results.
