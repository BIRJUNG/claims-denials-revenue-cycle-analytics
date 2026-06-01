# Push This Project to GitHub

This folder is ready to push to your GitHub account.

## Recommended repository name

`claims-denials-revenue-cycle-analytics`

## One-time push commands

Run these commands from inside this project folder:

```bash
git init
git branch -M main
git remote add origin https://github.com/BIRJUNG/claims-denials-revenue-cycle-analytics.git
git add .
git commit -m "Complete claims denials revenue cycle analytics portfolio project"
git push -u origin main
```

If the GitHub repository already has commits, use:

```bash
git pull origin main --allow-unrelated-histories
git add .
git commit -m "Complete claims denials revenue cycle analytics portfolio project"
git push origin main
```

## Turn on GitHub Pages

1. Open the repository on GitHub.
2. Go to **Settings → Pages**.
3. Under **Build and deployment**, choose **GitHub Actions**.
4. Push to `main` again or manually run the workflow from **Actions**.

The workflow will run tests, rebuild the pipeline outputs, build the dashboard, and publish `dist/index.html` to GitHub Pages.

## Local validation commands

```bash
python -m pip install -e ".[dev]"
python scripts/run_pipeline.py
python scripts/build_static_dashboard.py --output-dir dist
pytest -q
```

Expected result: all tests pass and `dist/index.html` is created.
