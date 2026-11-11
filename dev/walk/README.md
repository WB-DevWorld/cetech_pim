# Browser walk

Scripts that sign in to the laptop pilot site as the pilot Editor, Reviewer or Manager and work the desk screens, saving a screenshot at each step. They were written for the step 1 walk on 11 November 2026 and are kept so a later change can be looked at as each role without starting again. Laptop stack only.

## What they do and do not do

- Plain fields and link boxes are typed and picked the way a person would. Rows inside a table are added through the form's own row API and then saved with the form's Save.
- Workflow steps are pressed from the Actions menu.
- Every refused request, message box and console error is written to a `notes.txt` beside the screenshots.
- The `steps/` scripts are a record of one walk on one data set (pilot products 9, 1 and 6). Most of them create records, so they do not run twice on the same site. Copy one and change it for a new check.

## Run

Needs Node 24 or newer and Microsoft Edge. Install the one dependency once:

```bash
npm install
```

Set these in the shell, then run a step. Passwords are read from the environment only.

| Variable | Meaning |
| --- | --- |
| `WALK_OUT` | Folder for screenshots and notes. Keep it outside the repository |
| `WALK_PREFIX` | Optional letter put in front of each file name |
| `PILOT_BASE` | Site address. Default `http://localhost:8090` |
| `PILOT_EDITOR_PASSWORD`, `PILOT_REVIEWER_PASSWORD`, `PILOT_MANAGER_PASSWORD` | The three pilot logins |
| `PILOT_ADMIN_PASSWORD` | Only for a step that signs in as Administrator |

```bash
node steps/16_indicator_screens.js
```

`probe_item_access.sh` is separate from the browser steps: it asks the site for one Item's cost through every door a desk user has, as each pilot login, and prints LEAK or closed for each. Its header says how to mark the Item first.

`lib.js` holds sign-in, field entry, Save, the Actions menu and screenshots. `common.js` holds "create one record" and the picture route an Editor has to take today.

`steps/23_step7_approval.js` needs one person with two roles, which none of the three pilot logins has. Before it runs, give the Manager login the Editor role on the laptop site, and take it away again afterwards:

```bash
bench --site pilot.localhost execute frappe.utils.user.add_role --args '["pilot.manager@cetech-pilot.test", "PIM Editor"]'
```

```bash
echo 'frappe.get_doc("User", "pilot.manager@cetech-pilot.test").remove_roles("PIM Editor"); frappe.db.commit()' | bench --site pilot.localhost console
```

Never do this on the practice site.
