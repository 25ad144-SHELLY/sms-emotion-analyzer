# Putting EMOTIS online

[render.yaml](../render.yaml) describes three parts on [Render](https://render.com): a PostgreSQL database, the backend and the website.
**None of this has been run on Render yet.** It was tested on one computer with a stand-in for Render. Accounts count as working
online only after the checks in step 4 pass.

## Before you start
**Choose a database plan.** `render.yaml` uses the free one, so nothing costs money until you change it.

| Plan | Meaning |
|---|---|
| `free` | For trying it out. It stops working **30 days** after it is made, and Render deletes it with all accounts 14 days later. No backups. One per workspace. |
| A paid plan, such as `0.1c-256mb` | For real users. Change `plan` under `databases` before step 2, or upgrade later in the dashboard and in `render.yaml`. See [Render's prices](https://render.com/pricing). |

**Check the website's address.** Names on Render are shared by everyone. `emotis-web` looked unused on 26 December 2026. If Render gives
the website another address, such as `emotis-web-ab12.onrender.com`, change `EMOTIS_ALLOWED_ORIGINS` in `render.yaml` and the link in
[moved/index.html](moved/index.html). Until then, logging in gives "This address isn't allowed".

## 1. Test on GitHub
Commit the work on `phase-6-frontend`, push it and open a pull request into `development`. Leave out `.env` (Git ignores it) and
`backend.zip`. Wait until both jobs of the **Tests** workflow are green. This is also the first run of the account tests on GitHub.

**Merging puts it online**, because Render follows `development`. Do steps 2 and 3 right after it.

## 2. Create the parts on Render
Merge the pull request. Then open **Blueprints** in the Render dashboard:

- **EMOTIS is listed:** open it and choose **Manual sync** if it has not updated by itself. It should add `emotis-db` and `emotis-web`.
- **It is not listed:** choose **New > Blueprint**, this repository and the branch `development`. Render applies the file to the
  existing `emotis-api` because the name is the same.

Read the list of changes before you approve it. `emotis-api` must be updated, not created a second time.

You do not type in any secret. Render connects `DATABASE_URL` to the database and makes `EMOTIS_JWT_SECRET` once.

## 3. Watch the first start
Open the log of `emotis-api`. The tables are made first, then the server starts: `Application startup complete`.

| You see | Do |
|---|---|
| `DATABASE_URL is not set` | Sync the Blueprint again, then choose **Manual Deploy** |
| The database cannot be reached | Wait until `emotis-db` is available, then choose **Manual Deploy**. Both must be in the same region. |
| The website shows "This address isn't allowed" | `EMOTIS_ALLOWED_ORIGINS` is not exactly the website's address. It must not end with `/`. |

If a new version does not start, the one before stays online.

## 4. Check it online
Use made-up messages and accounts. In PowerShell:

```powershell
curl.exe -s -D - https://emotis-web.onrender.com/api/auth/me
```

It must show status `401`, `cache-control: no-store` and an answer in JSON. If it shows `cf-cache-status: HIT`, replies are being cached:
take the website offline and do not go on.

Then in the browser, at https://emotis-web.onrender.com:

1. Create an account. You arrive on the Dashboard. Reload the page: you are still logged in.
2. Analyze a message. It appears in History.
3. Open a **private window** and create a second account. Its History is empty. Analyze another message there.
4. Reload the first window. It shows only the first account's message.
5. Log out in the first window. `/history` now leads to the login page. The second window is still logged in.
6. Open `/login` directly in a new tab. The page loads, so the rewrite rules work.
7. Repeat steps 1 and 2 on a phone, and in Safari or Firefox if you can.
8. Wait 20 minutes without using it and open it again. It says that the backend is waking up, then works.

If login works but a reload logs you out, the cookie does not get through Render's rewrite. Do not work around that with
`EMOTIS_COOKIE_SECURE=false`. The backend would then have to serve the website itself, which needs a code change.

Last, do the check under [rate limit](../backend/README.md#rate-limit).

## 5. Send visitors of the old address to the new one
Only after step 4: in GitHub, open **Actions > Publish the moved page > Run workflow** on `development`. The old address then shows
[a page](moved/index.html) with a link. Until you do this, the old website stays there but can no longer analyze messages.

Results saved at the old address stay in each visitor's browser. The new website cannot read them, because browsers keep
addresses apart. The moved page lets people download or delete them. The import on the History page is for browsers that used EMOTIS
at the same address before, such as `http://127.0.0.1:5173` on your own computer.

The Actions variable `EMOTIS_API_URL` is no longer used and can be deleted.

## Looking after it
- **Backups:** the free database has none. For paid ones, see [Render's backups](https://render.com/docs/postgresql-backups).
- **Updates:** each merge into `development` is deployed after its tests pass. The tables are updated first.
- **Going back:** choose **Rollback** on `emotis-api`. This does not undo changes to the tables. So far there is only one version of them.
- **Log everyone out:** change `EMOTIS_JWT_SECRET` in the dashboard.
- **Not possible in the app yet:** resetting a forgotten password and deleting an account. If someone asks for deletion, remove their row
  from `users`. Their history goes with it.
- **You can read all users' messages** in the database. The History page tells users so.
