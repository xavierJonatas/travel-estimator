# Instructor travel estimator

A web page that estimates an instructor's travel cost: Delta flight or car, Enterprise rental, fuel, hotel and meals.
It runs on GitHub Pages. Gas prices and GSA meal rates refresh by themselves every week.

## Set it up (about 20 minutes, once)

**1. Get two free keys.** Each arrives by email.
- Gas prices: https://www.eia.gov/opendata/register.php
- Meal rates: sign up at https://api.data.gov/signup/ (GSA's page about the service: https://open.gsa.gov/api/perdiem/)

**2. Create the repository.** On GitHub choose **New repository**, name it (for example `travel-estimator`), choose **Public**,
tick **Add a README file**, and create it. The main branch must be called `main`, which is the default.

**3. Turn on the website.** In the repository open **Settings > Pages**. Under **Source** choose **GitHub Actions**.

**4. Add the keys.** Open **Settings > Secrets and variables > Actions > New repository secret** and add both:

| Name | Value |
|---|---|
| `EIA_API_KEY` | the EIA key |
| `GSA_API_KEY` | the api.data.gov key |

Never put a key in a file. Files in a public repository can be read by anyone.

**5. Upload the files.** On the repository's main page choose **Add file > Upload files**. Open the unzipped folder and drag in
`.github`, `scripts`, `site` and `README.md`, then choose **Commit changes**.
On a Mac, press Cmd+Shift+. in Finder to see the `.github` folder.

**6. Check it.** Open the **Actions** tab. The run "Update prices and publish" should finish with a green check after a minute or two.
The address is then shown in **Settings > Pages**, usually `https://YOUR-NAME.github.io/travel-estimator/`.

If no run appears, `.github` did not upload. Choose **Add file > Create new file**, type `.github/workflows/update.yml` as the name,
paste in the contents of that file, and commit.

## What updates by itself

| Price | Source | When |
|---|---|---|
| Gas, regular | U.S. Energy Information Administration: 10 city areas, 9 states, then regions | Every Tuesday and Wednesday morning |
| Meals (M&IE) | GSA rates for the 48 states and DC | Checked on the same days. Next year's rates are added once GSA publishes them, and used for days from October 1 |

To update at any time: **Actions > Update prices and publish > Run workflow**.

If an update fails or a price looks wrong, the page keeps the last good prices and the run is marked failed.
GitHub normally emails the person who set up the schedule. Open the run to read the reason.

## What you update by hand

- **Mileage rate.** Edit `site/settings.json` when the IRS changes its rate. The IRS usually announces the next year's rate in December.
- **Airfares, Enterprise prices and hotel prices** are typed into the page for each trip.

## Good to know

- The page and its code are public. Trips people enter stay in their own browser and are not sent to GitHub.
- GitHub Pages is not meant for running an online business or selling software: https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits
- Open the page through its web address. Opening `site/index.html` from a folder does not work, because it has to load its price files.

Data: U.S. Energy Information Administration; U.S. General Services Administration; cities from GeoNames (CC BY 4.0); airports from OurAirports.
Not affiliated with Delta Air Lines, Enterprise, Booking.com, Google, EIA or GSA.
