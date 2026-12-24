# Billing and Quotas

## Plans

| Plan | Price per month | Storage included | Requests per second |
|---|---|---|---|
| Starter | 0 euros | 10 GB | 5 |
| Standard | 49 euros | 1 TB | 50 |
| Business | 390 euros | 10 TB | 500 |
| Enterprise | by agreement | by agreement | by agreement |

Storage beyond the included volume costs 0.019 euros per GB and month. Downloads are free up to three times the stored volume; every further GB costs 0.01 euros.

## How usage is measured

Storage is sampled every hour and averaged over the month, so an object that exists for only half a month costs half the price. Objects smaller than 128 KB are counted as 128 KB. Applications that write many tiny files should pack them into archives first.

## Invoices

Invoices are issued on the second day of the month and are payable within 14 days. The currency is fixed when the account is created. Corrections are possible until the 20th; after that a credit note is issued with the next invoice.

Annual prepayment gives a discount of 12 percent. The amount is not refunded when an account is closed early, but it can be transferred to another account of the same company.

## Spending limits

Customers can set a monthly limit. They are notified at 50, 80 and 100 percent. At 100 percent new uploads are refused while downloads continue to work, so that a limit never takes a customer's own website offline.

## Quotas

An account can have up to 100 buckets, and a bucket can hold any number of objects. The quota for buckets can be raised to 1000 through a support ticket, which is normally handled within one working day.

API keys are limited to 25 per account. Use scopes and short-lived tokens instead of creating a key for each script.

## Failed payments

If a payment fails, we try again after 3, 7 and 12 days and inform the billing contact every time. When the grace period ends without payment, the account becomes read-only. It is closed 60 days later.
