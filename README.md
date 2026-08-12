# Vivek Grover - Applied AI Portfolio

This portfolio was created for the Career Development Online Portfolio assignment. It presents verified Applied AI, machine-learning, NLP, big-data, education, and employment information. The downloadable resume is published exactly as provided by Vivek and includes the contact information shown in the original document.

## Local preview

```bash
python3 -m http.server 4173
```

Open `http://127.0.0.1:4173/`.

## Validation

```bash
node --test tests/portfolio.test.mjs
```

## Deployment

The standalone portfolio is published from the root of the `main` branch in
[`VivekGrovr/Applied-AI-Portfolio`](https://github.com/VivekGrovr/Applied-AI-Portfolio).

### Netlify

1. Import the GitHub repository into Netlify.
2. Leave the build command empty.
3. Set the publish directory to `.` (the repository root).
4. Deploy the site.

The root `index.html` is the production entry point. No framework build is
required for the portfolio.
