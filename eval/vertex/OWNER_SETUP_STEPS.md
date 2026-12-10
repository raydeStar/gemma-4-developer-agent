# Vertex AI setup: owner steps (one time, about 15 minutes)

Project: `<gcp-project>` (signed in as <owner email>)

## Step 1: Enable Secret Manager
- Open https://console.cloud.google.com/apis/library/secretmanager.googleapis.com?project=<gcp-project>
- Click **Enable**. Vertex (Agent Platform) is already enabled.

## Step 2: Create the job service account
- Open https://console.cloud.google.com/iam-admin/serviceaccounts/create?project=<gcp-project>
- Service account name: `gemma-bench-runner`. The ID fills in automatically.
- Click **Create and continue**. In "Grant this service account access", add the role **Logs Writer**.
- Click **Continue**, then **Done**.

## Step 3: Store the Kaggle token as a secret
1. **Copy the token value.** Use whichever is easier:
   - In any of our Colab notebooks, e.g. https://colab.research.google.com/drive/1_ZtLzf-S834kLGz9UvpOc7m70MpuvleD, click the **key icon** (Secrets) in the left bar and copy the `KAGGLE_API_TOKEN` value.
   - Or create a new token at https://www.kaggle.com/settings: **API** section, then **Create New Token**.
2. Open https://console.cloud.google.com/security/secret-manager/create?project=<gcp-project>
3. Fill in the secret:
   - Name: `kaggle-api-token`
   - Secret value: paste the token.
   - Leave everything else at the defaults and click **Create secret**.

## Step 4: Let the job account read only that secret
- Open https://console.cloud.google.com/security/secret-manager/secret/kaggle-api-token/permissions?project=<gcp-project>
- Click **Grant access**.
  - New principals: `<service-account>`
  - Role: **Secret Manager Secret Accessor**
- Click **Save**.

## Step 5: Spend cap on Vertex AI ($100)
- Open https://console.cloud.google.com/billing/budgets and click **Create budget**.
- Choose **Spend cap enforcement**. Name it `vertex-cap-100` and click **Next**.
- **Scope:** project `<gcp-project>`; service **Gemini Enterprise Agent Platform (formerly Vertex AI)**. Click **Next**.
- **Amount:** $100. Click **Next**, then **Finish**.

If "Spend cap enforcement" isn't offered, skip this step; step 6 and the script's own $100 ledger still apply.

## Step 6: Alerts-only budget on the whole project ($100, credits not counted)
- Same page, https://console.cloud.google.com/billing/budgets: **Create budget**, then **Alerts only**.
  Name it `project-alert-100`.
- **Scope:** this project, all services.
- Under **Credits**, **untick every credit type**.
- **Amount:** $100. **Thresholds:** 25, 50, 75, 90 and 100% actual, plus 100% forecast. Click **Finish**.

## Done
Reply "vertex setup done". Claude then prepares the first job. You submit it from a Colab notebook with one
command that prints the price first; nothing runs until you add `--confirm`.
