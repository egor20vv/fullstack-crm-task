# Detecting and merging duplicate deals in a CRM

## Background

We run an international online school for children. We currently use Bitrix24 and plan to move to our own self-hosted CRM.

A parent might submit an application on our website, book a free lesson, and later pay tuition online. Each step can create a separate deal. Two sales reps may end up calling the same family, while the signed agreement and proof of payment end up in different records.

A parent can also enroll several children. The children may share the same contact details, but each needs a separate deal.

## Task

Build a module for our CRM that accepts applications, detects duplicates, and merges deals. No Bitrix24 integration is required.

For each application, the system must choose and explain one of three actions.

- Save the application as a separate deal.
- Automatically merge it with an existing deal.
- Keep both deals and flag them for manual review.

Sales reps should be able to see which details matched, what raised doubts, and which deal to continue working on.

## Provided data

This assignment uses a simplified data model based on Bitrix24. All examples are fictional.

| File | Contents |
| --- | --- |
| [tables.json](tables.json) | Initial structure of five PostgreSQL tables, including keys and relationships |
| [deal.schema.json](deal.schema.json) | JSON Schema for a deal, including contact links and custom field types |
| [contact.schema.json](contact.schema.json) | JSON Schema for a contact, including phone numbers, email addresses, and messaging accounts |
| [mock.json](mock.json) | Initial CRM state and sample requests |

### Storage model

The `deals` table stores deals. The `contacts` table stores people, typically parents or legal guardians. A contact can be linked to several deals. Each deal has exactly one primary contact and may have additional contacts. The `deal_contacts` table stores the primary contact flag and display order for each link.

A contact can have multiple phone numbers, email addresses, and messaging accounts. The `phones`, `emails`, and `im` arrays correspond to `contact_communications` records of type `PHONE`, `EMAIL`, and `IM`, respectively.

Our CRM has more than 350 custom fields for deals, and the set of fields changes over time. The examples include a subset of these fields. The initial model stores them in `custom_fields`.

| Fields | Purpose |
| --- | --- |
| `student_name`, `student_first_name`, `student_last_name`, `student_legal_name` | Student names from different sources, including the full legal name as it appears on official documents |
| `children_enrolling`, `grade` | Number of children enrolling from the family and the student's grade level |
| `payment_enrollment_id`, `payment_tuition_id` | Payment IDs for the enrollment fee and tuition |
| `signed_agreement`, `payment_proof` | Signed agreement and proof of payment, each stored as a single file ID |
| `birth_certificates`, `academic_transcripts` | Student documents and academic transcripts, each stored as a list of file IDs |
| `utm_source`, `utm_campaign` | Traffic source and marketing campaign |

The `files` table stores document metadata. For this assignment, you only need to work with metadata and file references. You do not need to upload actual documents.

### Analyze and improve the data model

Review the initial deal and contact schemas, identify their limitations, and **revise both schemas** to improve duplicate detection and preserve data during merges. This is a required part of the assignment.

You may change fields, tables, relationships, and constraints. Design for growing data volumes and make sure the application can still import the supplied examples without manual edits.

### Request format

In `mock.json`, the `initial_state` section contains the files, contacts, and deals already in the CRM. Preserve their IDs during import. Each entry in the `requests` array contains a `scenario` description and a request `body`. Send only `body` to the server. The description is for the reviewer's reference.

#### Example request body

```json
{
  "request_id": "req-03",
  "title": "Online application",
  "category_id": 1,
  "stage_id": "NEW",
  "created_at": "2026-03-10T12:00:00Z",
  "contacts": [
    {
      "contact": {
        "phones": [
          { "value_type": "MOBILE", "value": "+1 (202) 555-0102" }
        ]
      },
      "is_primary": true,
      "sort": 0
    }
  ],
  "custom_fields": { "student_name": "John Smith" }
}
```

The request body contains the deal fields without `id`, plus a `request_id` that identifies the operation. Set `request_id` aside before validating the deal against its schema. The nested `contact` object can reference an existing contact using `{"id": 101}` or provide a person's details without an ID. The CRM assigns IDs to new records. The application fills in missing system timestamps.

Start each run from a fresh copy of `initial_state`. Process requests in order so that each request sees the changes made by earlier requests in the same run. The last request repeats the first. When running that scenario on its own, execute the first request and then replay it within the same run.

## Duplicate detection

Decide how to tell whether two applications refer to the same student. Phone number formats and email capitalization may vary. Sometimes only a secondary contact matches. A student's name may contain a typo, appear in a different order, or occur only in the deal title or a comment.

Account for payment IDs, missing data, and conflicting information from different sources. Decide when the evidence supports an automatic merge and when a person should review the match.

### Pipelines and stages

| ID | Pipeline | Rule |
| --- | --- | --- |
| 1 | Sales US | Sales in the United States |
| 2 | Sales MENA | Sales in the MENA region, handled independently of Sales US |
| 3 | Enrollment | Student enrollment, relevant to both regions |
| 4 | Duplicates | Deals in this pipeline cannot be the primary deal |
| 5 | Reactivation | Deals in this pipeline cannot be the primary deal |

- In the sales pipelines, `NEW`, `CONTACTED`, `IN_PROGRESS`, `DEMO_SCHEDULED`, and `PAYMENT_PENDING` indicate ongoing work. When you find a duplicate, preserve the current sales process and the assigned rep.
- If the student is already enrolling, the active Enrollment deal takes priority over a sales deal.
- If the only match is a lost deal (`LOST`), continue with the new deal and keep the previous information accessible.
- Never automatically reopen a completed sale (`WON`). The `DUPLICATE` stage marks a duplicate that has already been processed.

When several deals qualify, use deterministic rules to select the primary deal. Keep in mind that the set of stages may change.

## Merging deals

After a merge, the sales rep should be able to continue working in a single deal record. Preserve relevant information from both deals, including contact links and documents. Users must be able to trace what happened to each original record.

For example, compare request `req-16` with deal `1001` in the initial dataset.

| Data | Deal 1001 | Incoming application |
| --- | --- | --- |
| Primary contact | 101 | 102 |
| Additional contacts | 102 | 101, 114 |
| Assigned rep | 15 | 24 |
| Amount | 1500 USD | 2000 USD |
| Grade | G5 | G6 |
| Agreement | 501 | 502 |
| Proof of payment | None | 507 |
| Student documents | 503, 504 | 504, 505 |
| Academic transcripts | 506 | Empty list |

Define rules for single-value and multi-value fields. For example, both agreements have the same file name but different IDs. How will the rep access both documents if the field holds only one file? What happens to file 506? How will you preserve contact links without affecting the contacts' other deals?

Distinguish between an omitted field, `null`, an empty list, an empty string, zero, and `false`. Decide which conflicts the system can resolve automatically. If the merge cannot be completed safely, preserve the original data and let the user decide.

## HTTP API

Build an HTTP API to run scenarios and retrieve run status, results, and history. Requests from `mock.json` and manually entered requests must use the same logic for deal creation, duplicate detection, and merging. Support viewing deals and resolving conflicts manually. Choose your own endpoints and response formats.

## Frontend — Duplicate detection dashboard

Build a React SPA. Reviewers should be able to run all examples from `mock.json` directly from the main screen, see a summary, and understand why the system made each decision.

### Running scenarios

- List the scenarios from `mock.json`. Include a **Run all** button and an option to run any single scenario.
- Let users paste custom JSON in the same format as `body` and execute it as a separate run.
- Show progress during execution, for example “7 of 18 processed.” If a request fails, show the reason and continue processing the remaining requests.

### Run results

Show totals for requests processed, new standalone deals, automatic merges, applications flagged for manual review, and errors. Report repeated deliveries separately so they do not inflate the counts of created or merged deals.

Below the summary, display a table with the scenario name, execution time, outcome, affected deal IDs, and a brief reason for each decision. Add a filter by outcome so users can quickly find errors or cases requiring review.

When a user opens a row, show the original request, the matches found, why the system selected the primary deal, and the data before and after processing. For merged deals, show what happened to the fields, contacts, and files.

For cases requiring manual review, let users compare deals, choose which values to keep, and either confirm the merge or mark the deals as distinct. Record both the system's original decision and the user's subsequent action in the history.

### Run history

Store runs in PostgreSQL. For each run, show the start date and time, duration, request count, and a summary of results. Users should be able to open any past run and see the same level of detail as for the latest run.

Starting a new run must leave previous results intact. History must remain accessible after a page refresh or application restart.

For example, run all scenarios, then run `req-16` separately. Reopen the first run and verify that you can still see how the system handled both agreements during that run.

Choose your own design and layout.

## Suggested test cases

Write automated tests for duplicate detection, primary deal selection, merging, and manual review. Check the resulting data as well.

- A parent has two children. A shared phone number must not cause the second child's deal to be lost.
- An application arrives again with the same `request_id`. Redelivery must not create another deal or repeat a merge.
- Two applications with different IDs arrive simultaneously. Check how this affects duplicate detection.
- An error occurs while transferring documents. Verify that the system does not leave the deals partially merged.
- While a rep compares two deals, one of them changes or is merged elsewhere. Consider how to prevent the rep from overwriting newer data.

## Deliverables

- A working backend and SPA dashboard for running scenarios, inspecting results, and browsing run history.
- PostgreSQL with migrations and a way to load the test data.
- Automated tests and instructions for running them.
- A brief README with the application and API URLs and instructions for starting the application, running scenarios, and running checks.

Time allowed — **3 calendar days**.

## Tech stack

- **Backend** — FastAPI
- **Frontend** — React
- **Database** — PostgreSQL

Choose any additional libraries and tools you need.

## GitLab CI/CD

Add a `.gitlab-ci.yml` file at the repository root. Before building the backend and frontend Docker images, the pipeline must run the tests and automatically check both codebases for common errors and compliance with the project's style conventions. If any check fails, the pipeline must fail without building the images.

Commit the check configurations to the repository. In the README, explain how to run the checks locally and list the prerequisites for running the pipeline.

You do not need to connect the repository to GitLab or deploy the application to a public server. We will review the configuration in the repository.

## Submission

Send us a link to your GitHub repository. You may keep it private if you grant us access for review. We'll discuss your schema changes, duplicate detection rules, and merge logic during the interview.

Keep the frontend and backend in separate directories in the same repository.

```text
crm-duplicate-detection/
├── backend/
├── frontend/
├── .gitlab-ci.yml
├── mock.json
├── docker-compose.yml
└── README.md
```

The entire application must start with a single command from the repository root.

```bash
docker-compose up
```

Once the application starts, the frontend, API, and database must be available. Migrations must run automatically. The dashboard must make the scenarios from `mock.json` available immediately without a manual data import.
