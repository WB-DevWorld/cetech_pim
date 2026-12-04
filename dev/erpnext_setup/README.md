# ERPNext set-up that needs no answer from Frank (Lane 2, step 12.2)

The ERPNext settings for CETECH Ghana from the plan "CETECH Ghana: ERPNext Suite setup plan" (Claude Doc, 26 Nov 2026) that can be scripted before Frank's 78 answers arrive. The questions and their defaults are in `Claude outputs/lane2_erpnext_setup/01_78_QUESTIONS_FILL_IN.md` in the project folder; "Q" below is a question number there, "item" a line of the plan's list of 35 settings (its section 6), "B" a line of `Claude outputs/go_live_72h_2026-11-27/02_INPUTS_FROM_FRANK.md`.

Set-up records and settings only. Nothing here makes an Item, a price, a stock entry or a ledger entry, and nothing needs a TIN, an account number, a wallet number, a password or a person's name.

## The files

| File | What it does |
| --- | --- |
| `setup_settings.py` | The settings, as 31 steps in the groups of the question sheet (A tax, B selling, C payments, E stock and buying, F people and access, G books, H technical). Dry run unless `--apply` |
| `laptop_fixture.py` | Laptop only: makes a fresh site look like production in the parts the steps touch, so a fresh site can stand in for the copy. Refuses a site whose name does not end in `.localhost`, or one that holds an invoice or a ledger entry |

## How to run

From the bench's `sites` folder, as plain Python (never through `bench console`):

```
../env/bin/python /path/to/setup_settings.py <site>                 # dry run: reads, says what would change
../env/bin/python /path/to/setup_settings.py <site> --apply         # writes, held steps left out
../env/bin/python /path/to/setup_settings.py <site> --apply --include-held
../env/bin/python /path/to/setup_settings.py <site> --group A,B     # only some groups (also --only A2,C4)
../env/bin/python /path/to/setup_settings.py --list                 # the steps, no site needed
```

- Each line says what was looked at, what was found and what happens: `already right`, `would change` (dry run), `changed`, `held`, `skipped` (with the reason) or `note`. The last line counts them.
- `--apply` writes everything in one go. If one step fails, the line says where and why and nothing from that run is kept.
- A second `--apply` changes nothing. A dry run after an `--apply` is the check that everything is as meant.
- Nothing printed carries a password, a key, a customer's details or an account number: a run of five or more digits in a name is shown as `...`.
- It does not change what a person has set differently: an account, template, rule or category that already exists with other values is reported as a `note` and left.
- Names the steps rely on, read on the copy of production on 4 Dec 2026, are at the top of `setup_settings.py`: company `CETECH Ghana`, till profile `Nmai Dzorn Branch`, customer `Walk in`, cost centre `Shared Operations`, card payments `Credit Card`, the sales tax templates `Exclusive - Ghana Standard Sales 2026` and `Inclusive - Ghana Standard Sales 2026`, the output tax accounts `Output VAT Payable`, `Output NHIL Payable`, `Output GETFund Payable`.

### Held steps

A held step is written and tried, and a dry run shows what it would change, but `--apply` leaves it out unless `--include-held` is given. The plan says a setting that waits for Frank keeps its current value on the copy until he answers.

| Step | Held because |
| --- | --- |
| B2 (Q11) | One of the ten answers the plan will not guess: till prices tax-included |
| E3 (Q55) | One of the ten: purchase order and receipt before a supplier bill |
| F2 (item 6) | ERPNext 16 sends each person, at their first sign-in after it is on, an email with the link that sets up their authenticator app. Production has no outgoing email account (item 34, waits for Q56), and the copy has email muted, so those people could not sign in. It needs outgoing email first, and each person's phone |
| G4 (item 9) | The plan switches it on at go-live, after the opening entries |

## The steps

"Default" is the value the script sets: the plan's recommendation or the sheet's default. Undo is by hand on the record's own form unless said otherwise. "Delete" is possible only while nothing uses the record; otherwise tick Disabled.

### A. Registration and GRA (tax)

| Step | Q / item | What it sets | Default | How to undo |
| --- | --- | --- | --- | --- |
| A1 | Q4, Q5 | Nothing: reads that there is no withholding-VAT category (7%) and no exemption certificate (Lower Deduction Certificate) | CETECH not named a withholding-VAT agent; no exemption | — |
| A2 | item 12 | Item tax template "Ghana Tax": adds NHIL 2.5% and GETFund 2.5% beside VAT 15% (used by no item today) | VAT 15, NHIL 2.5, GETFund 2.5, on the output tax accounts | Remove the two rows |
| A3 | item 12 | Item tax templates "Ghana Zero-rated" (the three taxes at 0%) and "Ghana Exempt" (the three marked not applicable). Given to no item | Made, unused | Delete both |
| A4 | item 13, Q20 | Tax categories Standard, Export, Exempt or relief | Made | Delete them |
| A5 | item 13, Q20 | Sales tax templates "Zero-rated - Ghana Sales 2026" (three rows at 0%, category Export) and "Exempt - Ghana Sales 2026" (no tax rows, category Exempt or relief); neither the default | Made, unused until a customer is marked Export or Exempt (Q20: "prepared, not used until needed") | Delete both |
| A6 | item 13, Q20 | Tax rules: a customer with category Export gets the zero-rated template, one with Exempt or relief the exempt one | Made | Delete the two rules |
| A7 | item 14 | Accounts WHT Payable - Goods, - Works, - Services, - Other (under Duties and Taxes) and eight withholding categories for income tax CETECH keeps back when it pays: goods 3%, works 5%, services 7.5% (each once a supplier passes GHS 2,000 in a year, then on the whole sum, on the net total), services by individuals 7.5%, rent residential 8%, rent commercial 15%, commission to agents 10%, directors' fees 20% (no threshold). Rates valid 1 Jan 2026 to 31 Dec 2027. Assigned to no supplier | As the plan's "Ghana rules rechecked" | Delete the eight categories, then the four accounts |

### B. Selling and prices

| Step | Q / item | What it sets | Default | How to undo |
| --- | --- | --- | --- | --- |
| B1 | Q12, item 15 | The tax-added template "Exclusive - Ghana Standard Sales 2026" becomes the default, so desk sales get tax added | Yes | Untick Default on the template |
| B2 | Q11, item 19 | **Held.** Till profile: Taxes and Charges = "Inclusive - Ghana Standard Sales 2026" (the till charges tax inside the shelf price) | Yes (same as B8) | Clear Taxes and Charges on the till profile |
| B3 | Q13 | Price list "Wholesale", for selling, in GHS, with no prices in it | Made | Untick Enabled, or delete it while it holds no price |
| B4 | item 25 | Customer "Walk in": customer group Individual; the till profile's default customer = Walk in | As the plan | Clear the group; clear Customer on the till profile |
| B5 | item 26 | Selling Settings: default customer group Individual, default territory Ghana | As the plan | Clear both boxes |
| B6 | item 27 | Stock Settings: "Auto insert Item Price if missing" off, so no sale or purchase writes a price by itself | Off | Tick it again |
| B7 | item 35 | A naming rule: a Sales Invoice that is a return (credit note) is numbered `ACC-SRET-2026-00001` and on; every other invoice keeps `ACC-SINV-` | As the plan | Tick Disabled on the naming rule; returns then take `ACC-SINV-` again |
| B8 | Q17 (cashier part) | Till profile: cashiers may not change a rate or a discount | Off for both (already so on production) | Tick them |
| B9 | Q18, item 16 | Accounts Delivery Income, Sales Zero-rated, Sales Exempt (under Direct Income) | Made | Delete while they hold no entry, or disable |

### C. Payments

| Step | Q / item | What it sets | Default | How to undo |
| --- | --- | --- | --- | --- |
| C1 | Q21, Q23, Q24, Q25, Q27, item 16 | Accounts: Card Settlement Clearing and Paystack Clearing (Bank type, under Bank Accounts); Till Cash, Cash in Transit, Petty Cash (Cash type, under Cash In Hand); Gateway Charges and Cash Over/Short (under Indirect Expenses); Withholding Tax Credits and Withholding VAT Credit (under Tax Assets); CIT Payable and GSL Payable (under Duties and Taxes). No money is put in any of them | Made | Delete while they hold no entry, or disable |
| C2 | Q21, item 17 | Way to pay "Credit Card" posts to Card Settlement Clearing (it has no account today) | As the plan | Remove the account row on Credit Card |
| C3 | item 17 | Ways to pay with no account for the company that were never used are switched off. On production: Bank Draft, Cheque, Wire Transfer. Cash, Mobile Money, Credit Card and anything with an account or a use are kept | As the plan ("unused modes disabled") | Tick Enabled again |
| C4 | item 20, B10, Q28 (part) | Till profile takes Cash (still the default), Mobile Money and Credit Card; refunds allowed back on each | B10's default: Cash, Mobile Money, Card; Q28: the refund goes back the way the customer paid | Remove the two rows; untick "Allow in returns" |

### E. Stock and buying

| Step | Q / item | What it sets | Default | How to undo |
| --- | --- | --- | --- | --- |
| E1 | Q47 | Accounts Import Duty, Freight Inwards, Clearing Charges, Inland Transport (under Stock Expenses, type "Expenses Included In Valuation"), for import costs added to stock | Duty, freight, clearing, inland transport | Delete while they hold no entry, or disable |
| E2 | Q50, item 21 | Till profile write-off of small change: account Write Off (was Cost of Goods Sold), cost centre Shared Operations (was Hardware Shop), limit GHS 0.50 (was 1) | GHS 0.50 | Set the three back |
| E3 | Q55, item 30 | **Held.** Buying Settings: a purchase order is needed before a receipt or bill, and a receipt before a bill | Yes / Yes | Set both back to No |
| E4 | Q49 | An approval rule: a purchase order above GHS 5,000 can be submitted only by the approver. Needs `--purchase-approver <login>` (Frank's); without it the step is skipped | Frank, above GHS 5,000 | Delete the Authorization Rule |

### F. People and access

| Step | Q / item | What it sets | Default | How to undo |
| --- | --- | --- | --- | --- |
| F1 | Q53 | Nothing: counts the enabled logins holding System Manager (4 on the copy) | Keep two: Frank and one service account. Removing the others needs the two logins named | — |
| F2 | item 6 | **Held.** Two-step sign-in (authenticator app) on, for the roles System Manager, Accounts Manager and Sales Manager; issuer name "CETECH ERPNext" | On | Untick Enable Two Factor Auth in System Settings and on the three roles |

### G. Books and periods

| Step | Q / item | What it sets | Default | How to undo |
| --- | --- | --- | --- | --- |
| G1 | item 2 | Account Sales Discounts (under Direct Income), and the company's "Default Payment Discount Account" = Sales Discounts (was Cash) | As the plan | Set the company box back; delete or disable the account |
| G2 | Q66, item 3 | Currencies USD and CNY enabled (already so on production); account Unrealised Exchange Gain/Loss (under Indirect Expenses) as the company's unrealised exchange gain/loss account | USD and CNY | Clear the company box; delete or disable the account |
| G3 | item 8 | Accounts Settings: the same supplier bill number cannot be entered twice for one supplier | On | Untick |
| G4 | item 9 | **Held.** Accounts Settings: immutable ledger on (a cancelled entry is reversed on the day of cancelling, so a closed month's figures never change) | On at go-live | Untick |

### H. Technical

| Step | Q / item | What it sets | Default | How to undo |
| --- | --- | --- | --- | --- |
| H1 | item 4 | System Settings: time zone Africa/Accra (was Etc/UTC; Ghana keeps UTC all year, so no time moves) | Africa/Accra | Set back to Etc/UTC |

## Left out, and why

Questions the sheet lists as needing no answer, which this script does not set:

| Q | Why not here |
| --- | --- |
| 16 | The rule (an Item's shop follows its Item Group) needs the Item Group to shop list, which follows Q15, and it is carried on Item defaults |
| 17 (supervisor part) | "Supervisor up to 10%" needs to know who the supervisor is (role or login); the cashier part is B8 |
| 18 (rest) | Putting delivery on the invoice is store-app work; the account is B9 |
| 28 (approval part) | "The supervisor approves" has no ERPNext switch without knowing who the supervisor is |
| 42, 62 | Opening stock costs and opening balances are stock and ledger entries (Phase 6) |
| 46 | Reorder levels are rows on Items |
| 57 | Credit-note approval needs the Accounts lead (Q54, no default) and a workflow on returns that would also reach till refunds |
| 61 | Sets nothing now: it is the date of the opening entries, and ERPNext makes the 2027 financial year itself a week before 2026 ends |
| 65 | ERPNext 16 refuses an accounting period that ends after today, and a new period is closed for every document type as it is made. So the monthly lock is a month-end step after each VAT return (Q64), not a setting to make now |
| 67 | No setting: ERPNext's bank statement import takes CSV as it is |
| 71 | The receipt layout is rebuilt with the E-VAT fields (item 22, waits for GRA); the paper width alone sets nothing |
| 6–10, 27, 31, 34, 35, 37, 40, 48, 58–60, 63, 64, 68–70, 72–78 | Set nothing in ERPNext now (the sheet's own list): routines, GRA's reply, store-app work, or later. 27's two accounts are in C1 |

Plan items not scripted: 1 (TIN, Q2), 5 and 10 (rounding, waits for GRA's sheet), 7 (backups, server access), 11 (see Q65 above), 16 in part (SSNIT Tier 1/2/3 Payable: payroll is later, Q58, and Tier 3 depends on Q59; production already has SSNIT Payable and PAYE Payable), 17 in part (Mobile Money for other networks, Q22), 18 and 29 (already right), 22 (receipt format), 23 (cashiers, Q52), 24 (closing the open till session is a staff action), 28 and 33 (Q51, four names), 30 (Q55, held as E3), 31 (Q15), 32 (stock), 34 (mailbox, Q56).

## Tried

On 4 Dec 2026, on the laptop, in containers of their own on the image the PIM site runs (Frappe 16.60.2, ERPNext 16.60.0, HRMS 16.60.0):

- **A fresh site**: set-up wizard for CETECH Ghana (abbreviation CETECH, GHS, Ghana, time zone Etc/UTC), then `laptop_fixture.py`. Dry run: 64 changes would be made, 11 already right, 9 held, 1 skipped (E4), 1 note (F1). `--apply`: 64 made. `--apply` again: 0. Then `--apply --include-held --purchase-approver Administrator`: 10 more; again: 0. Checked afterwards, writing nothing: a new return invoice is named `ACC-SRET-2026-00001` and a sale `ACC-SINV-2026-00001`; the tax rules pick the zero-rated and exempt templates; the default sales template is the tax-added one; "WHT Goods 3%" gives 3% from GHS 2,000 on 4 Dec 2026 and is on no supplier; the till takes Cash, Mobile Money and Credit Card with refunds; no Item, price, stock or ledger entry exists.
- **A throwaway copy of the real site** (the database of the backup of `pim.cetechbpa.com` taken on 4 Dec 2026 at 13:01, before the 0.20.1 upgrade), restored with the scheduler paused and email muted first: dry run only. The same 64, 11, 9, 1, 1 as the fresh site, line for line, apart from the count of administrators (4). Nothing was written. The copy was dropped afterwards.
