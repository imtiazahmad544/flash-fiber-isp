# Flash Fiber ISP Management System — Software Requirements Specification v1.4

Owner-controlled local ISP operations for Pakistan. Packages 3–100 Mbps, multi-company, special Facebook Marketplace and online-working packages, VLAN per package type. Staff: Billing Officer, Activation Officer, Auditor, Reporting Officer (view-only invoices), Owner (all permissions). Resellers hold owner rights only inside their own customer tenant, never over the main company, its settings or staff, or other resellers. Cash and online payments are verified with timestamp and TID/vTID duplicate prevention. Email alerts remind subscribers 2 days, 1 day and 4 hours before subscription expiry, and confirm every subscription renewal.

Requirements: 280 functional requirements. Date: 27 December 2026. Version 1.4 adds the Owner's page-by-page operating model (REQ-221 to REQ-280): public homepage reseller-request form, real-mode presentation with no demo/sample/example labels and no demo logins on the sign-in screen, clickable dashboard/subscriber/payment/report boxes that auto-filter, per-row Edit menus and create popups, lead stage flow New to Survey to Result, top-of-page Add/Issue/Create actions on Packages, Companies, Inventory and Complaints, Owner-only package purchase price with sale price on invoices, billing real-time search with advance-payment checkout, activation/RADIUS and network-monitoring best practice, field-worker device issue, reseller bandwidth-deal pricing, email Run Scheduler and Sender controls, audit suspicious/failed/double-operation filters with reversal-entry correction that preserves the hash chain, nine staff account types with a different registration form per role, fully editable settings including username/password, and a 45-minute inactivity session timeout with server-side logout invalidation. Version 1.3 adds the 17-item permission-filtered sidebar navigation model and five researched screens (Leads and Installations, Network Monitoring, Inventory and CPE, Complaints and Outages, Settings and Backup), so every role sees only the sections it is permitted to use. Version 1.2 added email expiry reminders (2 days, 1 day, 4 hours before expiry) and subscription-renewal email notifications with templates, opt-out, delivery log and idempotent no-duplicate sending. Version 1.1 added reseller tenant isolation and payment TID/vTID verification. SRS first; design and implementation follow Owner approval and Section 22 decisions.

## 1. Introduction

### 1.1 Purpose

This Software Requirements Specification (SRS) defines a complete ISP Management System for a Pakistan local internet service provider owned and controlled by one Owner. The system manages upstream companies, internet packages from 3 Mbps to 100 Mbps, special packages for Facebook Marketplace sellers and online-working users, separate VLANs for different package types, subscribers, billing and collections, activation and suspension, routers and inventory, complaints, resellers, email expiry and renewal alerts, reports, audit and security.

Each reseller is a separate tenant: the reseller has owner-level operational rights over the reseller's own customers only, while the main Owner retains the main company, global settings, upstream companies, packages, VLANs, main staff and every other reseller. The central design rule of this system is separation of duties: the person who takes money never activates internet, the person who activates internet never takes money, the Auditor can see everything but change nothing, and the Reporting Officer can view invoices and reports but cannot change any record. No two staff roles can collide, and no single staff member can complete a fraud alone.

### 1.2 Scope

- Upstream company management: Zalpro panel, Transworld, PTCL, Connect, Jazz, Zong and future companies, each with its own wholesale packages, prices, capacity, contract and VLAN mapping.
- Retail package management from 3 Mbps to 100 Mbps with different prices per company, plus special packages for Facebook Marketplace listing/selling and online working in Pakistan, each package type on its own VLAN.
- Subscriber management: Internet ID, name, area, contact, package, NIC number, router serial number, installation and service history.
- Billing: monthly invoices, installation and router charges, partial and advance payments, arrears, discounts, receipts, cash closing and reconciliation.
- Activation: installation workflow, PPPoE/RADIUS provisioning, suspension for non-payment, reactivation after payment, package change and termination.
- Inventory: routers/ONTs by serial number and MAC, issue/return, faulty and replacement tracking.
- Complaints and outage management with SLA timers and area incidents.
- Reseller tenant management: owner rights over own customers only, strict tenant isolation from the main company and other resellers, territory, wallet, commission and clawback.
- Cash and online payment types with payment timestamp, TID/transaction ID (vTID), verification workflow and duplicate-TID prevention.
- Email alerts: subscription-expiry reminders exactly 2 days, 1 day and 4 hours before expiry, plus a renewal-confirmation email after every successful renewal, with English/Urdu templates, opt-out, delivery log and idempotent no-duplicate sending.
- Reports for Owner, Auditor and Reporting Officer; immutable audit log; backup and restore.
- Permission-filtered sidebar navigation: 17 sections for the Owner, a permitted subset for every other role, and no visible entry for any section the user cannot open (Section 3.5).
- Phase-wise delivery: Phase 1 core operations, Phase 2 payment automation and customer portal, Phase 3 advanced network operations (Section 20).
### 1.3 Definitions

| Term | Meaning |
| --- | --- |
| Subscriber / User | A customer connection identified by a unique Internet ID. One person may hold more than one connection only under the NIC rules in Section 6. |
| Internet ID | Unique system-generated ID/username of a connection. Never reused after termination. |
| Upstream Company | The company from which bandwidth or a dealer panel is obtained, e.g. Transworld, PTCL, Connect, Jazz, Zong. Zalpro is treated as a dealer/reseller panel or ISP software panel, not as a bandwidth provider, unless the Owner proves a direct contract (Section 4.3). |
| Package | A sellable internet plan: speed, price, company, VLAN, RADIUS profile, data policy and category. |
| VLAN | Virtual LAN separating traffic of a package type, company or area on shared switches/OLT/router. |
| NAS / BNG | Network Access Server / Broadband Network Gateway, normally the MikroTik router that terminates PPPoE sessions. |
| RADIUS | Authentication and accounting server (FreeRADIUS) that decides who may log in, at what speed, and records sessions. |
| CPE | Customer Premises Equipment: router, ONT or wireless device installed at the subscriber premises. |
| Maker-Checker | The user who creates/requests a sensitive action can never approve it; a second authorised user must approve. |
| Main Owner | The owner of the main ISP company. Holds every global permission, subject to audit and no-delete rules. |
| Reseller Tenant | An isolated customer boundary owned operationally by one reseller. The main company's direct customers form the MAIN tenant; each reseller's customers form that reseller's tenant. |
| TID / vTID | Transaction ID / virtual transaction ID issued by a bank, wallet, Raast, 1Bill or payment gateway for an online payment. It identifies one payment and must never be reused to settle another invoice. |
| Subscription Expiry | The date/time (Asia/Karachi) at which the paid subscription period ends. Email reminders are scheduled at expiry minus 2 days, minus 1 day and minus 4 hours. |
| Renewal | Extension of a subscription period after verified payment or Owner-approved credit, producing a new expiry date/time and a renewal-confirmation email. |
| Email Alert / Delivery Log | A scheduled or event-triggered email and its permanent record: template, recipient (masked), scheduled/sent timestamps, provider message ID, status, attempts and failure reason. |
| FEFO / FUP | First-Expired-First-Out is not used here; FUP means Fair Usage Policy data cap after which speed is reduced. |

### 1.4 Owner's Stated Requirements (Source of Truth)

- One Owner manages everything and holds each and every permission.
- Packages from 3 to 100 Mbps; different companies have different packages with different prices.
- Special packages for Facebook Marketplace listing and for different online working in Pakistan.
- Different VLANs for different package types.
- Users record: Internet ID, area, contact, package, NIC number, router serial number.
- Companies include Zalpro, Transworld, PTCL, Connect, Jazz, Zong, etc.
- Staff: Billing Officer, Activation Officer, Auditor, Reporting Officer (view-only, can view all staff invoices made), Owner (all permissions).
- Staff roles and permissions must be analysed and listed so any two never collide.
- Resellers have owner rights on their own customers only, not on the main company, main-company settings or staff, direct customers, or other resellers and their customers.
- Payment types include cash and online payments; every online payment records its timestamp and TID/transaction ID (vTID), is verified, and duplicate TID use is prevented.
- Email alerts: expiry reminders 2 days before, 1 day before and 4 hours before subscription expiration, and an email notification on subscription renewal.
- The software must be extensive and include valuable features beyond those explained, based on real-world ISP software research.
- Page-by-page operating model (27 December 2026): homepage reseller request form; no sample/demo/example labels anywhere and no demo logins on the login screen; dashboard, subscriber, payment and report boxes are clickable and auto-filter; top-of-page Add/Create/Issue actions; lead flow New to Survey to Result with no standalone convert button; package purchase price visible to the Owner only, sale price on invoices; 45-minute inactivity logout, and browser Back after logout must never show a logged-in page. Full detail in Sections 2.4, 3.6 and 23.
## 2. Overall Description

### 2.1 Viewpoints Covered

| Viewpoint | Core need | System answer |
| --- | --- | --- |
| Owner | Full control, profit, no staff fraud | All permissions, approvals, margin per company/VLAN, exception reports, audit of own actions |
| Billing Officer | Fast invoicing and collection | Invoice/payment screens, receipts, reminders, daily cash closing; no activation rights |
| Activation Officer | Install and activate quickly | Job queue, router serial assignment, RADIUS activation; no money rights |
| Auditor | Detect fraud and error | Read-only everything, exception dashboard, reconciliation pack, spot-verification lists |
| Reporting Officer | See business numbers | View-only invoices of all staff and reports, masked NIC/phone, no export of personal data |
| Subscriber | Fair bill, working internet, easy payment, no surprise disconnection | Clear invoice, email reminders 2 days / 1 day / 4 hours before expiry, renewal-confirmation email, SMS/WhatsApp receipt, complaint number, payment methods, portal in Phase 2 |
| Reseller / Agent | Run own customer base like an owner, sell in own area, earn commission | Tenant isolation: own customers only; no main-company data/settings/staff, no other reseller; territory lock, wallet, commission on collected money only, clawback on default |
| Upstream Company / Panel | Correct recharge and expiry | Company-wise packages, panel balance/recharge records, adapter or manual fallback |
| Regulator / Law | Licence, KYC, logs, complaints | Configurable retention, complaint register, legal-request workflow, no hard-coded law |

### 2.2 Operating Assumptions

- Prepaid-first local ISP model: monthly package, cash and wallet collection, PPPoE authentication on MikroTik, FreeRADIUS as the enforcement point.
- Access network may be FTTH/GPON, Ethernet, or fixed wireless; the asset model supports OLT/PON/ONT and tower/AP/CPE both.
- Power and internet outages are normal: offline cash collection with pre-allocated receipt numbers and later sync is required.
- Licence position (PTA district class licence, local loop, or dealer of a licensed upstream) is an Owner decision recorded in the system; the software must not hard-code licence fees, tax rates or retention periods.
- Tax treatment (provincial sales tax/FED, advance tax on internet bills, FBR digital invoicing applicability) is configurable per province and customer type and must be confirmed with a tax adviser.
- Tenant isolation is enforced on the server and in the database for every screen, API, search, report, export, file, notification and background job. Hiding a menu or filtering only in the browser is not isolation.
- Email is a required alert channel for subscribers with a verified email address. Expiry is a date/time, not only a date, so the 4-hour reminder can be scheduled exactly; all displayed times are Asia/Karachi and stored in UTC.
- Prices of packages are Owner-entered. The starter catalogue in Appendix A carries starter prices the Owner edits to real company-wise prices before selling; it is not a market price claim.
### 2.3 Constraints

- No hard deletion of subscribers, invoices, payments or audit logs by any role, including Owner.
- NIC numbers are sensitive: encrypted at rest, masked on screens, never sent in WhatsApp/SMS, never used as Internet ID or PPPoE username.
- Facebook Marketplace and online-working packages must be sold on measurable features (VLAN, upstream, upload speed, QoS priority, static IP, support SLA). The system and staff must never promise guaranteed Facebook/Meta performance or bypass of any platform or national restriction.
- Deep packet inspection and content interception are out of scope. Lawful requests follow the restricted workflow in Section 15 only.

### 2.4 Public Homepage, Reseller Request and Sign-In (Real-Mode Presentation)

- **REQ-221:** The public homepage carries a reseller request form collecting the applicant's details (name, business name if any), contact (mobile/WhatsApp and email), estimated number of customers, area, and an optional description, submitted with a **Send Reselling Request** button. Submission validates contact format, rate-limits and bot-checks the form, shows a confirmation with a request reference, and creates a pending reseller request in the Owner's Resellers queue; it never creates a login, tenant or customer record by itself.
- **REQ-222:** The Owner reviews each reselling request (approve, reject, or ask for more detail) with the decision, reason and reviewer audit-logged. Approval starts the reseller registration form of REQ-228 pre-filled from the request; rejection keeps the request on record so a repeat application from the same contact/area is recognised. Duplicate pending requests from the same contact are merged/warned, never silently duplicated.
- **REQ-223:** Real-mode presentation everywhere: no screen, button, record, seed catalogue or document generated by the system carries a sample, demo or example label, watermark or banner. Starter data (packages, VLAN plan, areas) is presented as the company's own editable catalogue. Test/staging data lives only in a separate staging copy and can never be mixed into live records.
- **REQ-224:** The sign-in screen shows only the username and password fields and the sign-in action: no demo logins, no pre-filled credentials, no role-picker shortcuts and no hint of valid usernames. Failed sign-in gives one generic message that does not reveal whether the username exists, and is audit-logged under REQ-269.

## 3. Roles, Permissions and Non-Collision Rules

### 3.1 Role Definitions

| Role | Purpose | Hard boundary |
| --- | --- | --- |
| Owner | Owns the business; configures companies, packages, VLANs, prices, staff and approvals | All permissions, but every action audit-logged; cannot delete records or audit logs |
| Billing Officer | Creates/issues invoices, records payments, prints receipts, monitors email expiry/renewal alert queue and delivery failures, closes daily cash | Cannot activate, suspend or change package/VLAN/router; cannot approve own discount, reversal or write-off |
| Activation Officer | Survey, installation, router assignment, activation, suspension, reactivation, package-change execution | Cannot collect or record money, create/edit invoices, give discounts or change prices |
| Auditor | Independent checking of money, activations, exceptions and audit trail | Read-only. Cannot create, edit, correct, collect, activate or approve anything |
| Reporting Officer | Business reporting and invoice viewing across all staff | View-only invoices/reports with masked NIC and phone; no changes, no bulk personal-data export |
| Reseller (tenant owner) | Owner-level operation of own customers: leads, subscribers, own invoices/collections, service actions, own-tenant email alert log and reports inside the reseller tenant | Own tenant only. No main-company data/settings/staff, no direct customers, no other reseller or their customers, no upstream cost, package/VLAN/RADIUS configuration, and no approval of own commission, reversal, write-off or statement |
| Reseller Staff | Billing, activation, support or reporting work delegated by the reseller inside that one tenant | Cannot exceed the reseller's tenant or permissions; billing/activation separation still applies; invisible to and unmanageable by other resellers |
| Subscriber (Phase 2 portal) | Views own bill, package, usage; pays; raises complaint | Sees only own connection; no staff data |

### 3.2 Permission Matrix

| Action | Owner | Billing | Activation | Auditor | Reporting |
| --- | --- | --- | --- | --- | --- |
| Companies, packages, prices, VLANs | Full | View | View | View | View reports only |
| Create subscriber draft | Yes | Yes | Verify/install | View | No |
| Record payment / receipt | No (exception, logged) | Maker | No | View | View invoice |
| Discount / reversal / write-off | Checker (approve) | Request only | No | View | No |
| Activate / suspend / reactivate | Approve exception | No | Maker | View | No |
| Package change | Approve exception | Bill/request | Execute | View | No |
| Router serial / MAC change | Approve if repeated | No | Maker | View | No |
| NIC full view | Yes, logged | Masked | Masked | With reason, logged | Never |
| Reports | All | Own collections | Own jobs | All read-only | Invoices + reports view-only |
| Email templates, sender, schedule | Full | View queue/log; resend failed only | No | View log read-only | View summary only |
| Subscriber email opt-out | Full, logged | Record customer request | No | View | No |
| Bulk export | Approve | No | No | With reason + watermark | No personal data |
| Staff accounts and roles | Maker | No | No | Review | No |
| Delete record / audit log | Never | Never | Never | Never | Never |

### 3.3 Reseller Permission Matrix (Own Customers Only)

The word Owner in this matrix means owner rights inside one reseller tenant. It never means ownership of, or access to, the main company.

| Action | Main Owner | Reseller (own tenant) | Reseller Staff | Other Reseller |
| --- | --- | --- | --- | --- |
| Own-tenant leads and subscribers | Full, all tenants | Full create/edit/view | Delegated role only | No access |
| Main-company direct customers | Full | No access | No access | No access |
| Another reseller's customers | Full | No access | No access | Own tenant only |
| Own-tenant invoices, payments, receipts | Full, all tenants | Full operation, subject to maker-checker limits | Billing role only | No access |
| Own-tenant activation, suspension, package change | Full, all tenants | Execute/request only when payment and provisioning gates pass | Activation role only | No access |
| Own-tenant complaints and reports | Full, all tenants | Full own-tenant view and handling | Delegated role only | No access |
| Own-tenant email alerts and delivery log | Full, all tenants | Own-tenant view; approved templates only | Delegated billing role only | No access |
| Own reseller staff accounts | Full oversight | Create/disable within tenant quota and role limits | No | No access |
| Retail price for own customers | Sets catalogue, floor and ceiling | May set within Main Owner floor/ceiling; never below floor | No | No access |
| Packages, speed, company, VLAN, RADIUS profile | Full | Choose from published catalogue only | No | No access |
| Upstream companies, wholesale cost, margin, panel balance | Full | No access | No access | No access |
| Main-company settings, tax, licence, templates, integrations | Full | No access | No access | No access |
| Main-company staff and roles | Full | No access | No access | No access |
| Other resellers, territories, wallets, commission | Full | No access | No access | Own record only |
| Own wallet, commission and statement | Approve/settle | View and dispute; cannot approve own statement | View if delegated | No access |
| Discount, reversal, refund, write-off | Checker above limits | Request/approve only within Main Owner limits and never own entry | Request only | No access |
| Bulk export | Approve | Own tenant only, within export limits | No by default | No access |
| Audit log | All tenants, read-only | Own-tenant actions only, read-only | Own actions if delegated | No access |
| Delete record or audit log | Never | Never | Never | Never |

- **REQ-150:** Every customer-scoped record carries an immutable tenant owner: MAIN for direct customers or exactly one reseller ID. Leads, subscribers, invoices, payments, receipts, activation jobs, router assignments, tickets, messages, documents, wallet entries and reports inherit that tenant.
- **REQ-151:** A reseller has owner-level operational rights over records in the reseller's own tenant only. Those rights do not include main-company data, settings, staff, upstream companies, wholesale costs, global packages/VLANs/RADIUS, direct customers, another reseller, or another reseller's customers.
- **REQ-152:** Tenant scope is derived from the authenticated account on the server. A tenant ID, subscriber ID, invoice ID or filter supplied by the browser, mobile app or API client is never trusted as proof of access.
- **REQ-153:** Cross-tenant read, update, delete, payment, activation, export, file download and notification attempts are denied. The response must not confirm whether the other tenant's record exists, and the attempt is audit-logged for the Main Owner and Auditor.
- **REQ-154:** Search, dashboard counts, autocomplete, reports, exports, message logs, document links, cached pages and background jobs are tenant-filtered. Totals shown to a reseller contain own-tenant records only; no main-company or other-reseller total may leak through a count, chart, sequence gap or error message.
- **REQ-155:** The Main Owner, Auditor and authorised main-company staff may work across tenants only within their main-company role. Reporting Officer invoice view remains view-only with masked NIC/phone. Cross-tenant main-staff access is logged; it never grants that access to a reseller.
- **REQ-156:** A reseller may create and disable staff accounts only inside the reseller tenant, within Main Owner quota and permitted sub-roles. Reseller staff cannot see or manage main-company staff or another reseller's staff, and billing/activation non-collision still applies inside the tenant.
- **REQ-157:** The Main Owner publishes the package catalogue available to each reseller. A reseller may assign a published package and may set the own-customer retail price only inside the Main Owner floor and ceiling. A reseller cannot create or alter speed, upstream company, VLAN, RADIUS profile, wholesale cost or tax rules.
- **REQ-158:** Reseller service actions on own customers, including activation, suspension, reactivation and package change, execute only when the same payment, NIC, router, wallet/credit and provisioning gates required for main-company customers pass. Tenant-owner rights never override a failed gate.
- **REQ-159:** A reseller cannot approve the reseller's own commission, wallet settlement, statement, reversal, refund or write-off, and cannot approve a discount entered by the same account. Main Owner checker limits in Sections 7 and 11 continue to apply.
- **REQ-160:** Customer transfer between MAIN and a reseller, or between two resellers, requires Main Owner approval, effective date, balance/equipment/commission settlement and customer notification. History stays attached to the connection; the losing tenant loses access from the effective moment except for a Main Owner-approved read-only settlement view.
- **REQ-161:** Suspending or terminating a reseller immediately revokes reseller and reseller-staff sessions and API keys without deleting customers, invoices, payments or audit history. The Main Owner can continue serving those customers directly or transfer them under REQ-160.

### 3.4 Non-Collision Rules

- **REQ-001:** Each staff account has exactly one primary role. A person needing another function receives an Owner-approved role change; shared accounts are prohibited.
- **REQ-002:** Maker is never Checker: the same user cannot create and approve the same discount, reversal, write-off, activation exception, package change, router replacement or commission.
- **REQ-003:** Billing cannot activate and Activation cannot record money. These two permissions must never exist on one account, even temporarily.
- **REQ-004:** Auditor corrections are prohibited: the Auditor raises an exception; Billing/Activation correct it through a new entry; Owner approves where required.
- **REQ-005:** Reporting Officer invoice view shows invoice number, Internet ID, package, amount, collector, status and date; NIC is never shown and phone is masked.
- **REQ-006:** Owner override requires reason and two-factor confirmation, expires automatically, and appears in the daily exception report reviewed by the Auditor.
- **REQ-007:** Role or permission change takes effect only after Owner approval, revokes existing sessions of that user, and is audit-logged with old and new values.
- **REQ-008:** Delegated approval by Owner is time-boxed to maximum 7 days, amount-limited, and cannot include staff-account creation or bulk-export approval.

### 3.5 Sidebar Navigation and Screen Inventory (17 Owner Sections)

Research basis: real ISP platforms (Splynx, Sonar, Powercode, Azotel SIMPLer, UISP) organise the operator console around CRM/leads, subscribers, packages, billing, payments, provisioning/RADIUS, network monitoring, inventory/CPE, ticketing/outages, resellers, messaging, reports, audit and settings. Flash Fiber adopts that proven inventory, filtered by the non-collision role rules in Section 3.4. The five screens added in v1.3 are Leads and Installations, Network Monitoring, Inventory and CPE, Complaints and Outages, and Settings and Backup; Email Alerts and Staff and Roles join the Owner sidebar so the Owner reaches every section from one navigation.

| # | Sidebar section | Purpose | Owner | Billing | Activation | Auditor | Reporting | Reseller (own tenant) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | Dashboard | Role KPIs, alerts, exceptions | Full | Own | Own | Read-only | View-only | Own tenant |
| 2 | Subscribers | Internet ID, area, contact, package, NIC, router SN | Full | View + contact | View + service | Read-only masked | No | Own customers |
| 3 | Leads and Installations | Enquiries, feasibility, survey, install jobs, scheduling | Full | View + convert to invoice | Install jobs | Read-only | No | Own leads |
| 4 | Packages and VLANs | 3-100 Mbps, company prices, special packages, VLAN registry | Full | View prices only | View profile only | Read-only | No | Published catalogue only |
| 5 | Companies and Upstream | Zalpro, Transworld, PTCL, Connect, Jazz, Zong, cost, capacity | Full | No | No | Read-only, cost masked | No | No |
| 6 | Billing and Invoices | Invoices, arrears, receipts, cash closing | Full | Full | No | Read-only | View-only all staff invoices | Own invoices |
| 7 | Payments and TID | Cash/online types, timestamp, TID/vTID verification | Full | Full | No | Read-only | View-only | Own payments |
| 8 | Activation and RADIUS | Activation gates, PPPoE/RADIUS, suspend/reactivate, drift | Full | No | Full | Read-only | No | Own service requests |
| 9 | Network Monitoring | NAS/OLT/node status, online users, VLAN utilisation, outages | Full | No | View + diagnose | Read-only | No | Own-customer status only |
| 10 | Inventory and CPE | Router/ONT serial and MAC, issue/return, faulty, stock | Full | View charges only | Issue/return | Read-only | No | Allocated stock only |
| 11 | Complaints and Outages | Tickets, SLA timers, area incidents, resolution | Full | View billing tickets | Resolve technical | Read-only | View counts only | Own tickets |
| 12 | Resellers | Tenants, territory, wallet, commission, isolation | Full | View settlements | No | Read-only | View summaries | Own earnings only |
| 13 | Email Alerts | 2-day/1-day/4-hour reminders, renewal email, delivery log | Full | Queue/log + resend failed | No | Read-only log | Counts only | Own-tenant log |
| 14 | Reports | Collection, margin, outstanding, movement, exports | Full | My reports | My jobs | Read-only | View-only + approved export | Own reports |
| 15 | Audit Trail | Hash-chained immutable action log | Full | No | No | Read-only full | No | Own-tenant actions only |
| 16 | Staff and Roles | Accounts, one role each, permission matrix | Full | No | No | Read-only roster | No | Own staff only |
| 17 | Settings and Backup | Company profile, tax, templates, integrations, backup/restore | Full | No | No | Read-only status | No | Own profile only |

- **REQ-206:** The sidebar is generated from the signed-in account's permissions, never hard-coded per screen. A section the user has no permission for is not rendered at all — no greyed-out entry, no count badge, no search result and no keyboard shortcut reveals it. Hiding is a usability rule only; the server independently denies direct URL/API access to every unpermitted section and logs the attempt.
- **REQ-207:** The Owner sidebar contains exactly the 17 sections in the table above, in that order, each with an icon and a text label. Every other role sees only its permitted subset from the same table: Billing Officer 11 sections, Activation Officer 9, Auditor all 17 read-only, Reporting Officer 7 view-only, Reseller 16 own-tenant sections (labelled My where tenant-scoped). Role subsets never add a section outside the 17.
- **REQ-208:** Permission changes take effect on next sign-in and immediately revoke live sessions for removed sections. Sidebar badges show only counts inside the user's permission and tenant scope, so a badge can never leak another tenant's or role's workload.
- **REQ-209:** Leads and Installations screen: lead source (walk-in, phone, Facebook Marketplace enquiry, reseller, referral), area feasibility against company/VLAN capacity, survey result, quoted package and installation/router charges, appointment scheduling, assigned Activation Officer, and conversion to subscriber only after NIC, router serial and first-payment gates pass. Duplicate lead by phone/NIC/address is warned before creation; lost leads keep a reason for Owner marketing reports.
- **REQ-210:** Installation jobs carry a checklist (fiber/drop, router serial and MAC scanned, PPPoE test, speed test result, customer signature/photo where consented) and cannot be marked complete while any mandatory item or gate is missing. Rescheduling keeps history; overdue jobs alert the Owner.
- **REQ-211:** Network Monitoring screen: NAS/BNG, OLT, switch and node status, online PPPoE sessions versus authorised subscribers, per-VLAN and per-company utilisation, unknown-online and suspended-online drift alerts from Section 8.4, and upstream capacity warnings before a company/VLAN saturates. Monitoring is read/diagnose for Activation; device configuration stays Owner/technical only (REQ-133).
- **REQ-212:** Network Monitoring never exposes another tenant's customers to a reseller: resellers see service status for own customers only, without NAS credentials, upstream cost, other VLANs' utilisation or MAIN topology detail.
- **REQ-213:** Inventory and CPE screen: router/ONT stock by serial number and MAC, model, purchase source and cost (Owner/Auditor only), status (in stock, issued, faulty, under repair, returned, written off), assigned subscriber/Internet ID, issue/return history and low-stock alerts. One serial/MAC can be issued to exactly one active subscriber; replacement keeps the old device history linked.
- **REQ-214:** Inventory write-off, stock adjustment and cost editing require Owner approval; Activation may issue/return allocated devices but cannot change cost, delete stock or write off a missing router. Missing-device ageing appears in Auditor exceptions.
- **REQ-215:** Complaints and Outages screen: ticket categories (no internet, slow speed, billing, router, shifting, package change), priority, SLA timer by category, assigned officer, customer updates by SMS/WhatsApp/email, and resolution code. Billing tickets route to Billing, technical tickets to Activation; neither can close the other's category without reassignment being logged.
- **REQ-216:** Area outage incidents group affected subscribers by area/node/VLAN, publish customer notice, pause individual SLA clocks under Owner policy, and record root cause and restoration time. Repeat-complaint and SLA-breach reports feed the Owner dashboard.
- **REQ-217:** Settings and Backup screen (Owner only for changes): company profile and licence, tax configuration, invoice/receipt numbering, email/SMS/WhatsApp templates and sender identity, payment merchant accounts, RADIUS/NAS integration status, retention periods, user-session policy, and encrypted backup schedule with last-success status and restore-test record. Every settings change is audit-logged with old and new value; secrets are write-only and never displayed back.
- **REQ-218:** Backup restore is Owner-initiated with Auditor notification, requires a typed confirmation and reason, and after restore the RADIUS reconciliation and suspended/terminated checks run before service enforcement resumes, so restored data can never resurrect unpaid or terminated users (Section 19).
- **REQ-219:** The Customer Portal is a separate customer navigation (My Bill, Payments, Package, Complaints, Email Alert Preferences, Service Status) and is not counted in the 17 staff sidebar sections; customers never see staff sections, and staff never use the portal as a back door into another account.
- **REQ-220:** Every screen in the inventory has a defined empty state, loading state, permission-denied state that confirms nothing about hidden records, and search that respects role, tenant and masking rules. Screen titles, sidebar labels and report headings use identical wording so staff training and audit references match.


### 3.6 Staff Account Creation by Role and Field Workers

- **REQ-225:** Staff and Roles creates nine account types: Field Worker, Technician, Cashier (Billing), Activation Officer, Network Monitoring Officer, Inventory Manager, Auditor, Owner and Reseller. Each account holds exactly one role; the non-collision rules of Section 3.4 apply unchanged, so a Cashier can never activate, an Activation Officer/Technician/Field Worker can never take or record money, the Auditor changes nothing, and only the Owner holds global settings, purchase prices and approvals.
- **REQ-226:** Every role has a different registration form showing only the fields that role needs: common identity fields (full name, NIC, mobile/WhatsApp, area, username, password set under REQ-275) plus role fields — Field Worker (assigned areas, vehicle/transport note, device-issue eligibility), Technician (skill areas, assigned nodes/areas), Cashier (counter/branch, cash limit, receipt series), Activation Officer (assigned areas, NAS scope), Network Monitoring Officer (monitored NAS/nodes, alert channels), Inventory Manager (store/location, stock categories), Auditor (scope, report pack schedule), Owner (recovery contact, two-factor enrolment), Reseller (the REQ-228 form). Fields outside the role are not rendered and cannot be submitted.
- **REQ-227:** Staff and Roles contains a dedicated Field Workers section listing every field worker with contact, assigned areas, today's surveys/installations/complaint visits, devices currently issued to them (Section 9) and status. Lead surveys (REQ-240), complaint resolution (REQ-263) and inventory issue (REQ-260) select the field worker from this section, never from free text, so work and devices always trace to a named person.
- **REQ-228:** Reseller registration (from an approved REQ-221 request or created directly by the Owner) captures reseller details plus the full bandwidth deal: territory/areas, estimated and committed customers, companies/packages covered, bandwidth deal pricing (per-Mbps or per-package purchase rate, sale-price floor/ceiling, commission rule), wallet/cash limits, staff quota and enabled modules. Nothing in the deal is editable by the reseller; changes are Owner-made, effective-dated and audit-logged (REQ-266).
- **REQ-229:** Role boundaries for the new account types: Technician resolves assigned technical tickets and installation faults but cannot bill, activate outside an assigned job, or change packages/prices; Network Monitoring Officer watches NAS/OLT/node health, sessions and alerts (Section 8) and raises incidents but cannot collect money, edit subscribers or change RADIUS profiles; Inventory Manager receives, issues and returns stock (Section 9) but cannot sell, bill or write off without Owner approval; Field Worker performs surveys, installations support and complaint visits assigned to them and sees only assigned jobs/customers. None of these roles can approve its own work where maker-checker applies.
- **REQ-230:** Creating, editing, disabling or re-roling any account requires the Owner (a reseller only for own-tenant staff within quota), forces password reset on first sign-in, revokes live sessions on role/permission change (REQ-208), and is audit-logged with old and new role. Disabled accounts keep their history; usernames are never reused.

## 4. Upstream Companies and Dealer Panels

### 4.1 Company Master

- **REQ-009:** Owner can create companies such as Transworld, PTCL, Connect, Jazz, Zong, Cybernet/StormFiber and future providers with contact person, phone, email, contract/account number, service area and status (active, standby, suspended, expired).
- **REQ-010:** Each company record stores wholesale packages: purchased bandwidth/capacity, monthly cost, installation charges, taxes, contract start/end, renewal date and technology (fiber, DIA, broadband, LTE/5G backup, wireless).
- **REQ-011:** Each company maps to its WAN interface, gateway, VLAN range, IP pool and routing policy where applicable.
- **REQ-012:** Company dashboard shows active subscribers, sold bandwidth versus purchased capacity, utilisation percentage, revenue collected, wholesale cost and estimated margin.
- **REQ-013:** Contract expiry alerts fire 60, 30 and 7 days before expiry; expired company packages cannot be sold to new subscribers.
- **REQ-014:** Company cost or capacity change is effective-dated; historical margin reports never change retroactively.

### 4.2 Company-Wise Retail Packages

- **REQ-015:** The same speed may exist under different companies at different prices, e.g. 20 Mbps via Company A and 20 Mbps via Company B are separate sellable packages.
- **REQ-016:** Every retail package must reference exactly one upstream company or panel and one wholesale package, so cost and margin are always calculable.
- **REQ-017:** Subscriber transfer between companies is a controlled workflow: new package, new VLAN/profile, billing adjustment, activation task and audit entry.

### 4.3 Zalpro and Dealer Panels

Research finding: Zalpro/ZalPro in Pakistan is found as a dealer/sub-dealer reseller panel and as ISP CRM/billing software, not as an upstream bandwidth provider. The system therefore models Zalpro, and similar panels such as SAS4, FB Solution/Fiberish, Ebone or DMA, as panel adapters. If the Owner holds a direct Zalpro contract proving otherwise, the Owner can reclassify it as a company; the data model supports both without redesign.

- **REQ-018:** Panel record stores panel name, provider company, dealer account, balance, recharge cost per package, expiry rule and API availability (API, manual, or none).
- **REQ-019:** Recharge/renewal through a panel records subscriber, package, cost, panel transaction reference, operator and timestamp; duplicate recharge of the same subscriber for the same period is blocked.
- **REQ-020:** Panel balance low alert fires at an Owner-set threshold; failed panel recharge goes to an exception queue and never marks the subscriber paid-and-active silently.
- **REQ-021:** Where no stable API exists, the system provides a manual panel-work queue with checklist and confirmation entry; scraping or automating a reseller login against upstream terms is prohibited.
- **REQ-022:** Panel expiry date and system expiry date are reconciled daily; mismatch older than 24 hours appears in the Auditor exception list.


### 4.4 Company Screen Controls, Capacity and Deal Price

- **REQ-245:** The Companies screen has **+ Add Company** at the top. Adding a company captures name, type (bandwidth provider or dealer/panel such as Zalpro), contact, contract dates, total capacity in Mbps, deal price (per-Mbps or per-package wholesale rate), covered areas and VLAN range. Capacity in Mbps is a first-class field: committed/sold Mbps against it is tracked per company.
- **REQ-246:** Every company row has an Edit action for capacity, deal price, contract and contact details, effective-dated and audit-logged so historical margin reports keep the deal price that applied at the time. The system warns before sold capacity exceeds company Mbps capacity and blocks overselling beyond an Owner-set overcommit ratio; deal price visibility follows REQ-243 (Owner, and Auditor in reconciliation only).

## 5. Packages, Special Packages and VLANs

### 5.1 Package Master

- **REQ-023:** Owner creates packages from 3 Mbps to 100 Mbps (and beyond later) with download speed, upload speed, monthly price, installation fee, router charge/rent, taxes, data cap/FUP and throttled speed, burst speed where offered, contention note and validity days.
- **REQ-024:** Each package has a category: Home, Business, Facebook Marketplace Seller, Online Working, Gaming/Low-Latency, Dedicated/Static-IP, Staff, Trial.
- **REQ-025:** Each package binds to one company/panel, one VLAN, one RADIUS profile/group, one IP pool and one QoS/traffic class. Staff select the package; speed and VLAN are never typed manually for a subscriber.
- **REQ-026:** Package price change is effective-dated with price history. Existing issued invoices never change; subscribers move to the new price from the next cycle unless Owner approves otherwise.
- **REQ-027:** Package can be retired for new sales while existing subscribers continue until migrated; retired package cannot be assigned to a new subscriber.
- **REQ-028:** Trial package limits: maximum 3 days, maximum 10 Mbps, Owner approval, auto-expiry, separate trial report. Staff package requires Owner approval and monthly review.

### 5.2 Special Packages: Facebook Marketplace and Online Working

These packages serve sellers who list and manage products on Facebook Marketplace and users who work online from Pakistan (freelancers, remote employees, online shops, content uploaders). Their value is measurable network quality, not application promises.

- **REQ-029:** Marketplace Seller package provides a dedicated VLAN, higher upload speed than the equivalent home package, priority QoS queue, optional static/public IP, and priority support SLA.
- **REQ-030:** Online Working package provides a dedicated VLAN, low-contention upstream selection, symmetric or high-upload option, optional static IP for VPN/CCTV/remote access, optional backup-upstream failover, and priority support SLA.
- **REQ-031:** Special packages may carry a premium price and different installation/router terms, all Owner-configured per company.
- **REQ-032:** Marketing text stored in the system for special packages must describe only measurable features: speed, upload, VLAN separation, priority, static IP, support level. Guaranteed platform performance claims are prohibited in templates.
- **REQ-033:** Special-package subscribers are reported separately: count, revenue, complaints, average resolution time and churn, so the Owner can prove whether the premium is earned.

### 5.3 VLAN Design

- **REQ-034:** VLAN registry stores VLAN ID (1-4094), name, purpose (package type, company, area, management), router/site, IP pool, PPPoE server binding and status. Duplicate VLAN ID on the same router/site is blocked.
- **REQ-035:** Default plan: separate VLAN per package category (Home, Marketplace, Online Working, Business), with optional subdivision by company or area as the network grows. The VLAN plan is in Appendix B.
- **REQ-036:** Package change automatically moves the subscriber to the target package VLAN/profile through RADIUS CoA/disconnect where supported; otherwise an activation task is created and the mismatch is tracked until closed.
- **REQ-037:** Management VLAN for routers/OLT/switches is separate from subscriber VLANs; Billing, Reporting and Auditor roles have no network-device access.
- **REQ-038:** Daily mismatch report lists billed package versus provisioned profile versus actual VLAN. Mismatch older than 24 hours alerts the Auditor; mismatch above 1 percent of a VLAN freezes new activations on that VLAN pending Owner review.


### 5.4 Package and VLAN Screen Controls and Price Visibility

- **REQ-241:** The Packages screen has **+ Add Package** and **+ Add VLAN** buttons at the top. Add Package captures category, company, download/upload speed, purchase price, sale price, VLAN, RADIUS profile and fees; Add VLAN captures VLAN ID, purpose/category, company/area scope and IP pool, blocking a duplicate VLAN ID on the same router (Appendix B).
- **REQ-242:** Every package row has its own Edit action. Editing a package is effective-dated: existing subscribers and already-issued invoices keep the price/profile they were sold under until their next renewal or an explicit package change, and every edit shows old and new values in the audit log.
- **REQ-243:** The package purchase (cost) price is visible to the Owner only — not to Billing/Cashier, Activation, Technician, Field Worker, Network Monitoring, Inventory, Reporting or any reseller, on any screen, report, export, search result or API response. The Auditor sees purchase price only inside margin/reconciliation reports. Margin is therefore computable by Owner/Auditor without leaking wholesale cost to selling staff or resellers.
- **REQ-244:** The sale price is the single customer-facing price: it appears on invoices, receipts, the subscriber record, lead quotations, the customer portal and reseller published catalogue, always identical for the same package and effective date. No screen may show a different customer price for the same package; discounts appear as separate invoice lines, never by editing the sale price on one invoice.

## 6. Subscribers (Users) and CRM

### 6.1 Subscriber Record

- **REQ-039:** Subscriber record contains: Internet ID (system-generated, unique, never reused), full name, NIC number, mobile number, WhatsApp number, alternate contact, email address (required for email alerts; verified before alerts are enabled, with a recorded reason if the customer has no email), area, mohalla/street, house/shop identifier, landmark, GPS pin optional.
- **REQ-040:** Tenant fields: tenant owner (MAIN or reseller), territory and originating reseller/staff. Service fields: package, company/panel, VLAN (derived from package), installation date, billing cycle date, PPPoE username, assigned IP or pool, MAC binding where used.
- **REQ-041:** Equipment fields: router/ONT serial number, MAC address, model, ownership (ISP-owned, customer-owned, rented, installment), installation photo reference optional.
- **REQ-042:** Status lifecycle: Lead, Pending Installation, Active, Suspended (non-payment), Suspended (fault/admin), Disconnected, Terminated. Terminated records are archived, never deleted.
- **REQ-043:** Documents: NIC copy reference, signed agreement or OTP acceptance, installation evidence. Document access is role-restricted and logged.
- **REQ-044:** Complete timeline per subscriber: registration, verification, installation, payments, package changes, suspensions, reactivations, complaints, router replacements, email alerts sent/failed/opted-out, staff actions and notes.

### 6.2 Identity and Duplicate Controls

- **REQ-045:** NIC format is validated (13 digits), stored encrypted, displayed masked as 35202-*******-1 style. Full NIC reveal requires authorised role, reason entry and audit log.
- **REQ-046:** One NIC may hold maximum 2 active connections by default (such as home and shop). A third connection is blocked pending Owner approval with proof of separate premises.
- **REQ-047:** Same mobile number on more than 3 active subscribers requires Owner approval. A staff member's own mobile cannot be a subscriber contact.
- **REQ-048:** Router serial number and MAC must be unique among active subscribers; duplicate serial or MAC blocks activation.
- **REQ-049:** Duplicate warning fires on same NIC, same mobile, same router serial, same MAC, or same name plus area, before a new subscriber is saved.
- **REQ-050:** Business subscriber additionally records business name, NTN/STRN where applicable, authorised person name and NIC, and authority letter reference.
- **REQ-051:** Verification status is tracked as copy received, manually checked, upstream verified, or rejected, with verifier and date. The system must not assume direct NADRA biometric access.

### 6.3 Leads and Installation Pipeline

- **REQ-052:** Lead pipeline stages: Inquiry, Feasibility Check, Quotation, Installation Scheduled, Converted, Lost with reason. Lead source (walk-in, referral, reseller, Facebook, WhatsApp) is recorded.
- **REQ-053:** Feasibility check records area coverage, nearest node/OLT/AP, company availability and package availability before any promise is made to the customer.
- **REQ-054:** Installation job is assigned to Activation Officer with due time, required equipment and checklist; job completion requires router serial, MAC, package confirmation and speed-test result entry.


### 6.4 Subscriber Screen Controls and Lead Stage Flow

- **REQ-235:** The Subscribers screen opens with clickable summary boxes (total, active, inactive, expiring soon, expired) that auto-filter the list below to that status when clicked, with the active filter highlighted and removable. Box counts and filtered totals always agree, within the user's role and tenant scope.
- **REQ-236:** A filter row sits above the subscriber list with Area, Active, Inactive, Expiring Soon and Expired filters, plus one search box matching phone, NIC, name, area and Internet ID (partial match, real-time as the user types). Filters and search combine, survive opening and closing a record, and NIC search/results stay masked per REQ-140.
- **REQ-237:** Each subscriber row has an Edit menu with exactly: Edit Details, Edit Package, Print Invoice and Delete User. Edit Details and Edit Package open permission-checked forms (package change follows Section 8 gates and effective dating); Print Invoice prints the subscriber's latest or selected invoice; Delete User is a soft delete/termination only — reason required, Owner or permitted role only, blocked while balance, issued device or active RADIUS session is unresolved, record retained and audit-logged, Internet ID never reused (Section 2.3 no-hard-deletion rule).
- **REQ-238:** A **+ Create Subscriber** button opens a create popup with Cancel and Create actions. Cancel closes without saving anything; Create validates NIC, contact, area, package and router serial gates (Section 6.2) before saving, and a validation failure keeps the popup open with the entered data intact and the failing field marked.
- **REQ-239:** The Leads screen has **+ Add Lead** at the top. Each lead row carries one stage button that advances New to Survey to Result, with a Delete button beside it at every stage; there is no standalone Convert button anywhere on the screen. Delete requires a reason, keeps the lead in history for marketing reports, and is audit-logged.
- **REQ-240:** Advancing New to Survey opens the survey popup, which takes the assigned field worker's name selected from the Field Workers section (REQ-227), survey date/time, feasibility result and notes. Advancing Survey to Result opens a Result dropdown with exactly three outcomes: Convert to Subscriber, Unavailable Service, or Customer Did Not Respond. Convert to Subscriber runs the REQ-238 create flow pre-filled from the lead and still enforces NIC, router serial and first-payment gates; the other two outcomes close the lead with that reason, keep it reportable, and allow re-opening only as a new lead linked to the old one.

## 7. Billing, Invoicing, Payments and Collections

### 7.1 Invoicing

- **REQ-055:** Monthly recurring invoices are generated automatically per billing cycle with package charge, installation/router/static-IP charges, arrears, advance adjustment, discount, taxes and total payable.
- **REQ-056:** Invoice states: Draft, Issued, Partially Paid, Paid, Overdue, Cancelled, Written Off. Issued invoice amount, package and period are immutable; correction is only by linked credit note or debit note.
- **REQ-057:** Invoice shows business name, licence/registration numbers entered by Owner, invoice serial, Internet ID, subscriber name, area, package, period, due date, previous balance and payment methods. NIC is never printed in full.
- **REQ-058:** Pro-rata formula is fixed: charge equals monthly price multiplied by active days divided by days in month, applied to mid-cycle activation, package change and termination as defined in business rules.
- **REQ-059:** Package upgrade takes billing effect after payment of the difference; downgrade takes effect next cycle unless Owner approves pro-rata credit.
- **REQ-060:** Month close lock: after the 5th of the next month the previous month is locked; later corrections are adjustment entries in the current month with Owner approval.

### 7.2 Payments

- **REQ-061:** Payment types are cash and online. Cash records receipt serial, collector, amount, date/time received and date/time entered. Online types include bank transfer/IBFT, JazzCash, Easypaisa, Raast, 1Bill, debit/credit card and payment-gateway payments, each with provider, merchant account, payment timestamp, TID/transaction ID (vTID) and verification state (Section 7.5). A screenshot alone is not payment proof.
- **REQ-062:** Partial payment is allowed with a promised due date within 7 days; advance payment creates wallet/credit balance applied to future invoices.
- **REQ-063:** Every payment generates a system receipt with sequential number, QR verification code, amount in figures and words, package, period, collector name and remaining balance. Receipt is sent by SMS/WhatsApp immediately and, where the payment renews the subscription, the renewal-confirmation email in Section 13.2 is queued in the same transaction; no message means the customer should treat the payment as unrecorded.
- **REQ-064:** Payment cannot be edited or deleted. Correction is reversal plus new payment, both visible, with customer notification for reversal.
- **REQ-065:** Backdated payment entry is allowed maximum 1 day by Billing Officer; older backdating requires Owner approval and reason. Payment date and entry timestamp are stored separately.
- **REQ-066:** Automated online payments: 1Bill consumer number per subscriber/invoice, Raast dynamic QR/request-to-pay, JazzCash/Easypaisa merchant APIs with signed webhooks, duplicate-payment protection and idempotency keys, automatic receipt and reactivation.
- **REQ-067:** Merchant accounts must be in the business name. Personal wallet collection is flagged as an exception in reports because it breaks reconciliation and tax records.

### 7.3 Discounts, Reversals, Refunds and Write-Offs

- **REQ-068:** Discount policy is system-enforced: 0-5 percent Billing request plus Owner approval or pre-approved campaign code; above 5-10 percent Owner approval, maximum 1 month; above 10 percent Owner approval with expiry, maximum 3 months; above 25 percent prohibited except documented Owner special case reported separately; 100 percent free only Owner-approved staff/trial/compensation with expiry maximum 30 days.
- **REQ-069:** Discount applied after payment collection requires refund or credit note to the customer; silent price change after cash collection is blocked.
- **REQ-070:** Reversal after 7 days requires Owner plus Auditor review; after month lock, reversal is only a credit note in the current month.
- **REQ-071:** Refund is paid to the original payment method/wallet/bank where possible, never cash by the same officer who collected.
- **REQ-072:** Write-off is allowed only after 90 days overdue with recovery attempts recorded. Monthly write-offs above 0.5 percent of billed revenue require written Owner justification in the monthly report.
- **REQ-073:** Officer exception alerts: reversals above 3 per month or above PKR 10,000 per month trigger Auditor investigation.

### 7.4 Cash Control and Reconciliation

- **REQ-074:** Daily cash closing: Billing Officer enters physical cash count; system compares with recorded cash. Variance PKR 1-500 requires same-day explanation; above PKR 500 or 0.5 percent of daily cash alerts Owner and Auditor; above PKR 2,000 suspends cash-collection rights pending Owner review.
- **REQ-075:** Cash held overnight by one officer must not exceed PKR 50,000 without bank/wallet deposit proof.
- **REQ-076:** Daily three-way reconciliation: invoices issued equals payments recorded plus outstanding; cash recorded equals cash counted plus deposits. Variance target is PKR 0.
- **REQ-077:** Offline collection uses pre-allocated receipt number ranges per officer; unused and missing receipt numbers must be accounted for. Any missing offline receipt creates an Auditor exception.
- **REQ-078:** Offline entries must sync within 24 hours of restoration; late entry blocks new cash collection by that officer until cleared. Offline cash limit per officer is PKR 20,000.

### 7.5 Payment Types, Timestamp, TID/vTID Verification and Duplicate Prevention

| Payment type | Channels | Required evidence | Settlement rule |
| --- | --- | --- | --- |
| Cash | Counter cash, field collection, offline receipt | Sequential receipt serial, collector, received timestamp, entered timestamp, cash-closing entry | Cleared when recorded and included in cash closing; variance rules apply |
| Bank transfer | IBFT, same-bank transfer, cheque clearing | Bank, merchant/business account, TID/reference, value timestamp, amount, payer name/account masked | Pending until bank statement/API verification matches amount and TID |
| Mobile wallet | JazzCash, Easypaisa | Provider, merchant account, TID/vTID, provider timestamp, payer wallet masked | Pending until provider API, merchant portal or statement verification matches |
| Raast | Raast ID, IBAN, dynamic QR, request-to-pay | Raast/payment reference, TID/vTID where issued, provider timestamp, payer account masked | Pending until bank/provider confirmation matches |
| 1Bill | Consumer number bill payment | 1Bill consumer number, aggregator/bank TID, paid timestamp, amount | Pending until aggregator/bank confirmation matches invoice |
| Card / gateway | Debit card, credit card, hosted checkout | Gateway, merchant ID, TID/vTID, authorisation code, provider timestamp, card last 4 only | Pending until gateway webhook/settlement verification; chargeback state tracked |

- **REQ-180:** Every payment records payment type and channel, tenant, subscriber, invoice, amount, currency, collector/recording user, status and three separate timestamps where applicable: customer/provider payment timestamp, system recorded timestamp, and verification timestamp. Timestamps are stored in UTC, displayed in Asia/Karachi, and the provider's original timestamp text is retained when supplied.
- **REQ-181:** Every online payment requires provider, receiving merchant/business account, amount and TID/transaction ID (vTID). Where the provider issues them, RRN/STAN, authorisation code, 1Bill consumer number, payer account/wallet masked, fee and settlement reference are also stored. Full card number, PIN, OTP and wallet password are never stored.
- **REQ-182:** A TID/vTID is unique for its provider and receiving merchant account after normalisation of spaces, hyphens and letter case. The same normalised TID/vTID can settle only one payment record. A second entry against any invoice, subscriber or tenant is blocked as a duplicate and routed to an exception queue without revealing the first payment's customer or tenant.
- **REQ-183:** Duplicate checks run before posting and again at verification: exact TID/vTID match blocks; same provider, amount, payer and timestamp within an Owner-configured window warns as a possible duplicate; identical proof-image hash warns. Warning override requires a different authorised checker and reason, and never overrides an exact TID/vTID block.
- **REQ-184:** Online payment states are Initiated, Pending Verification, Verified/Cleared, Rejected, Duplicate Blocked, Reversed and Chargeback. Only Verified/Cleared money may clear an invoice, reactivate service, earn commission or count as collected revenue. Pending money is shown separately and never silently treated as paid.
- **REQ-185:** Verification matches provider, merchant account, TID/vTID, amount and payment timestamp against the provider API/webhook, bank/wallet statement, merchant portal or aggregator report. Amount, merchant-account or TID mismatch keeps the payment pending/rejected and creates a Billing/Auditor exception; staff cannot edit the TID to force a match.
- **REQ-186:** Manual online-payment entry is maker-checker controlled: the recording user cannot verify the same payment. Screenshot/proof upload is supporting evidence only. Verification records verifier, method, source reference and verification timestamp.
- **REQ-187:** API/webhook payment posting is idempotent: repeated webhook, retry, double click, browser refresh or offline-sync replay with the same provider event ID or TID/vTID returns the original payment result and creates no second receipt, credit, commission or reactivation.
- **REQ-188:** A reversed, refunded or chargeback online payment keeps its TID/vTID permanently consumed. The TID/vTID cannot be reused for another invoice. Reversal/chargeback creates a linked negative entry, restores the invoice balance, notifies the customer and follows approval rules in Section 7.3.
- **REQ-189:** Cash has no TID/vTID and must never be given a fake one. Cash is identified by sequential receipt serial plus collector and received timestamp. Entering a cash payment as online, or an online payment as cash to bypass TID verification, is blocked by required-field and reconciliation checks and reported as an exception.
- **REQ-190:** Resellers and reseller staff may record and view payments only for own-tenant customers and only into Main Owner-approved merchant accounts or the reseller wallet model configured by the Main Owner. Duplicate-TID checking is global across MAIN and all resellers, but the duplicate response reveals no other tenant's customer, amount or invoice.
- **REQ-191:** Daily payment reconciliation is by type, provider and merchant account: system verified total, provider/bank statement total, fees, pending, rejected, duplicate-blocked, reversed and chargeback amounts. Unverified online payments older than 24 hours and statement lines with no system payment appear in the Auditor exception pack.


### 7.6 Billing Screen Controls, Advance-Payment Checkout and Payment Editing

- **REQ-247:** The Billing screen carries a real-time search on the left side of the screen, placed lower in the layout below the summary area, matching as the user types (hashing/instant search) across Internet ID, subscriber name and every other billing field (phone, invoice number, area, package, amount, TID). Results update without a search button, respect role/tenant/masking, and selecting a result loads that subscriber's billing panel.
- **REQ-248:** The selected subscriber's billing panel shows pending (outstanding) amount prominently, plus unpaid bills and paid bills each with month, date and amount, so counter staff answer "how much is pending and for which months" from one panel. Totals reconcile to the ledger (REQ-126); a bill's status shown here is the same status shown on the invoice, reports and portal.
- **REQ-249:** Marking a paid bill unpaid again (make-unpaid) is a permissioned action: Cashier/Billing may request it with a reason, only the Owner or an Owner-delegated checker approves it, the original payment is reversed by entry (never deleted), any renewal/activation it funded is flagged for review, and the whole chain is audit-logged and visible in Auditor exceptions. No role can make-unpaid its own collected payment without a checker.
- **REQ-250:** Any invoice — current, paid, unpaid, old month, own-tenant reseller invoice within scope — can be printed/reprinted from Billing, the subscriber Edit menu (REQ-237) and Reports drill-down. Reprints are marked as reprints with print count, user and timestamp logged; printed content always matches the stored invoice snapshot.
- **REQ-251:** Advance-payment checkout: selecting a user shows the user's name and total outstanding amount, a Full/Partial dropdown (Full defaults the payable amount to the total outstanding; Partial allows a lesser amount), and an Advance field defaulting to 0. The checkout total is payable amount plus advance; nothing is pre-filled into Advance by the system.
- **REQ-252:** Adding an advance amount adds the price of the package being activated/renewed to the checkout: when staff enter an advance or select a package for activation in the same checkout, the activated package's sale price (REQ-244) is added as its own line, the grand total updates live, and the receipt itemises outstanding settled, package price and advance balance carried forward. Advance balance is subscriber credit, applied to future invoices automatically and never treated as collected revenue until applied.
- **REQ-253:** The Payments screen top boxes (today's collection, cash, online, pending TID, reversed) are clickable and auto-filter the payment list like REQ-232. Every payment row has an Edit button to change status and details (payment type, TID/vTID, timestamp, allocation) under permission: edits are correction entries preserving the original values in history, status changes follow verification rules (Section 7.5), duplicate-TID checks re-run on any TID edit, and money-affecting edits need checker approval per REQ-249.

## 8. Activation, Provisioning and Network Enforcement

### 8.1 Activation Workflow

- **REQ-079:** Activation is permitted only when all gates pass: NIC verified, contact verified, router serial and MAC unique, package/company/VLAN assigned, first payment and installation fee cleared or Owner-approved credit exception expiring in 24 hours.
- **REQ-080:** Activation Officer executes activation; Billing Officer cannot. Activation generates PPPoE credentials from the system; manual router accounts outside the system are prohibited.
- **REQ-081:** Customer receives activation SMS/WhatsApp on the subscriber mobile. If that mobile matches a staff number, activation is flagged.
- **REQ-082:** Installation speed test (download/upload, timestamp, officer) is recorded. Provisioned speed differing from package by more than 20 percent without congestion note prevents job closure.
- **REQ-083:** Activation Officer alerts: more than 10 activations per day or more than 3 after 9 PM notifies Owner.

### 8.2 RADIUS and PPPoE Enforcement

- **REQ-084:** Architecture: Subscriber System to FreeRADIUS to MikroTik/BNG to PPPoE/Hotspot subscriber. The database is the source of truth; RADIUS and router are the execution layer. Speeds are never typed locally on the router as the permanent record.
- **REQ-085:** RADIUS profile per package carries rate limit (such as MikroTik-Rate-Limit), IP pool or static IP, simultaneous-session limit of 1 by default, and FUP policy.
- **REQ-086:** CoA/Disconnect support: suspension, reactivation and package change take effect on the live session immediately, not only at next login.
- **REQ-087:** Accounting interim update every 5 minutes records session start/stop, IP, MAC, NAS, usage and disconnect reason for billing disputes and retention.
- **REQ-088:** NAS/router registry: name, IP, location/area, vendor, model, services, RADIUS secret reference (never displayed), status and config-backup state. Unique RADIUS secret per router.
- **REQ-089:** Hotspot module (Phase 2): captive portal, vouchers/prepaid cards, time/data plans and walled-garden payment page for suspended users.

### 8.3 Suspension, Reactivation and Termination

- **REQ-090:** Default billing rhythm is Owner-configurable, such as invoice on the 1st, due on the 7th, reminders on the 5th and 7th, grace to the 10th, auto-suspend on the 11th at 00:00. Any licence-mandated notice period overrides the default and is configured, not hard-coded.
- **REQ-091:** Auto-suspension must kick the live RADIUS session. Database-only suspension while the user remains online is a critical defect.
- **REQ-092:** Extension: Billing requests maximum 3 days, Owner approves; maximum 2 extensions per subscriber per 6 months; third requires partial payment of at least 50 percent. Manual keep-online override expires within 72 hours.
- **REQ-093:** Reactivation requires full outstanding payment or Owner-approved installment plan. Activation Officer cannot reactivate on verbal promise.
- **REQ-094:** Termination after 60 days unpaid creates router-recovery task; NIC and phone are blocked for new activation until dues are cleared or Owner waives with reason.
- **REQ-095:** Active-but-unpaid users older than 24 hours after grace appear red to Owner and Auditor; target is zero. Overdue active users above 2 percent of base trigger daily Owner alert.

### 8.4 Drift and Unknown-User Detection

- **REQ-096:** Every 15 minutes the system reconciles active subscribers, RADIUS authorised users, online PPPoE sessions and NAS user list where API is available.
- **REQ-097:** Online user not in database: alert within 15 minutes, auto-disable after 1 hour unless Owner approves. Suspended/terminated user online: session kicked within 15 minutes.
- **REQ-098:** Traffic above 100 MB after suspension, or monthly usage above 50 GB with no paid invoice, creates a critical investigation case.
- **REQ-099:** Router configuration is backed up daily with hash comparison. Emergency bypass mode during RADIUS outage requires Owner approval, auto-expires in 4 hours, and lists everyone who came online during bypass.
- **REQ-100:** Restore from backup requires Owner action plus Auditor notification; suspensions and terminations are replayed before users may come online, so terminated users never return through an old backup.


### 8.5 Activation, RADIUS and Network Monitoring Best Practice

Research basis: Splynx, Sonar, Powercode, Azotel SIMPLer, UISP and MikroTik/FreeRADIUS practice — billing state drives RADIUS authorisation, accounting proves usage, Change-of-Authorization/disconnect enforces changes on live sessions, and monitoring watches NAS/OLT health, session drift and capacity before customers complain.

- **REQ-254:** RADIUS is the single enforcement point: package, speed profile (rate limit), IP pool/static IP, simultaneous-session limit and suspension state are pushed to RADIUS on activation, package change, suspension and reactivation, and live sessions receive a CoA or Disconnect-Request so a suspended or downgraded user does not keep old access until reconnect. Every push records request, NAS acknowledgement and failure retry; a failed push queues and alerts, never silently diverges.
- **REQ-255:** RADIUS accounting (start, interim-update, stop) is stored per session with Internet ID, NAS, IP, MAC, bytes and disconnect reason, feeding usage/FUP, unknown-online and suspended-online drift detection (Section 8.4) and complaint diagnosis. Interim updates are required from every NAS so a crashed session does not look online forever; stale sessions are closed by rule and flagged.
- **REQ-256:** Activation screen shows, per job/subscriber, the full gate checklist state (NIC verified, router serial/MAC assigned, first payment or approved credit, VLAN/IP pool assigned, PPPoE test result) and blocks activation while any gate is red, naming the missing gate. Activation Officer, Technician and Field Worker see only assigned jobs; none can override a payment gate — only Owner-approved credit opens it, audit-logged.
- **REQ-257:** Network Monitoring polls NAS/BNG, OLT, switches and nodes (SNMP/syslog/API as each device supports) for up/down, CPU/memory, interface and PON-port status, online session count, per-VLAN and per-company Mbps utilisation against capacity (REQ-246), latency/loss to key nodes, and upstream link saturation, with history graphs (hour/day/month) and threshold alerts to the Network Monitoring Officer and Owner before saturation or mass disconnection. A node-down event auto-groups affected subscribers and can raise the outage incident of REQ-264.
- **REQ-258:** Monitoring distinguishes authorised-online, unknown-online, suspended-online and authorised-offline counts continuously; any unknown or suspended session online beyond the reconciliation window (NFR-03) raises a drift alert with one-click disconnect for permitted roles. Monitoring data is read/diagnose for Technician/Activation, alert-and-incident for the Network Monitoring Officer, and device configuration remains Owner/named-technical only (REQ-133); resellers see own-customer service status only (REQ-212).

## 9. Inventory and CPE Management

- **REQ-101:** Inventory covers routers, ONTs, switches, access points, fiber, connectors, cables and accessories with serial number, MAC, model, supplier, purchase date, cost, warranty and condition.
- **REQ-102:** Stock locations: main store, area store, with Activation Officer, installed at subscriber, faulty, returned, scrapped. Every movement records responsible staff member and tenant allocation. A reseller sees only stock allocated to that reseller or installed at own-tenant customers; main-store and other-reseller stock quantities are hidden.
- **REQ-103:** Router issue to a subscriber links serial/MAC to Internet ID; replacement retires the old serial, records reason, notifies Billing automatically and sends customer OTP/SMS confirmation.
- **REQ-104:** More than 2 router replacements for one subscriber in 90 days requires Owner approval.
- **REQ-105:** Low-stock alert per item at Owner-set level; faulty stock cannot be issued; scrapped stock requires Owner approval.
- **REQ-106:** Access-network assets support both models: OLT/PON port/splitter/ONT serial/optical power for FTTH, and tower/AP/sector/CPE MAC/signal for fixed wireless.
- **REQ-107:** Phase 3 TR-069/ACS: remote reboot, Wi-Fi configuration, firmware campaign and diagnostics for supported CPE only.


### 9.1 Inventory Screen Controls and Field-Worker Issue

- **REQ-259:** The Inventory screen has **Issue** and **Add** buttons at the top. Add registers new stock (device type, model, serial/MAC where applicable, quantity for consumables, purchase source; cost Owner/Auditor-visible only per REQ-243). Issue starts the issue flow of REQ-260. Stock lists filter by type, status, location and holder.
- **REQ-260:** Device types include Android box, remote, PowerBeam, LiteBeam, steel wire, router/ONT and Owner-added types. Devices and material are issued to field workers for new connections: Issue selects the field worker (REQ-227), the new customer (lead or subscriber) and the device(s)/material with quantity, and records issue date, job reference and expected installation. One serialised device can be issued to exactly one holder/customer at a time; steel wire and similar material issue by measured quantity with wastage/return recorded.
- **REQ-261:** Issue supports both a walk-in customer (created or selected at the counter) and an existing subscriber, and the issued device links to that customer record on installation completion or returns to stock if the job fails. Field-worker holdings ageing (issued but not installed/returned) appears on the Field Workers section and in Auditor exceptions; loss/damage write-off needs Owner approval (REQ-214).

## 10. Complaints, Tickets and Outages

- **REQ-108:** Complaint categories: no internet, slow speed, frequent disconnect, billing, payment not reflected, router fault, fiber cut, area outage, other. Each complaint receives a number, priority, SLA timer, assignee and escalation path.
- **REQ-109:** Ticket is linked to subscriber, package, company, VLAN, area, router serial and complaint history; authorised staff see previous complaints before responding. A reseller sees and handles tickets only for own-tenant customers; an area outage notice may be shared without exposing another tenant's customers.
- **REQ-110:** Area outage incident groups many subscribers under one incident with affected area/VLAN/company, start/end time, cause and customer notification record.
- **REQ-111:** Outage compensation policy is configurable, such as verified outage above 24 continuous hours equals 1 day credit, above 72 hours equals 3 days credit, maximum 30 percent of monthly bill without Owner approval. Credit requires a matching outage incident, not a verbal claim.
- **REQ-112:** Complaint register is retained per configured policy and exportable for licence/consumer reporting. Resolution requires outcome note; reopening a closed ticket keeps full history.
- **REQ-113:** Load-shedding and power events per area/node are logged so grid fault, upstream fault, last-mile fault and customer-premises fault are separated in SLA reporting.


### 10.1 Complaint Screen Controls and Resolution Capture

- **REQ-262:** The Complaints screen has **Create Ticket** and **Declare Outage** buttons at the top. Create Ticket captures subscriber, category, priority, area and description; Declare Outage creates the area/node/VLAN incident of REQ-216, groups affected subscribers and publishes the customer notice in one flow.
- **REQ-263:** Resolving a ticket requires recording the technician or field worker who resolved it (selected from Staff and Roles, REQ-227), the area, and a contact number for the visit/customer confirmation, plus resolution code and notes. A ticket cannot be closed with the resolver, area or contact blank; customer confirmation (call/message) is recorded where obtained.
- **REQ-264:** Every ticket row has Edit and status buttons (for example Assign, In Progress, Resolved, Closed, Reopen) gated by role and category routing (REQ-215): billing tickets stay with Cashier/Billing, technical tickets with Technician/Field Worker/Activation, and a status change records actor, timestamp and note. Reopened tickets link to the original so repeat-complaint reporting (REQ-216) stays honest.

## 11. Resellers and Agents

A reseller is the owner of one isolated customer tenant, not a co-owner of the main company. Inside that tenant the reseller can run the customer operation; outside that tenant the reseller has no data, setting, staff or approval rights. The Main Owner remains responsible for upstream companies, packages, VLANs, network provisioning rules, tax/licence settings, main staff and final settlement.

### 11.1 Tenant Ownership and Commercial Rules

- **REQ-114:** Reseller profile: name, NIC, area/territory, commission rule, settlement cycle, cash limit and status. Reseller sells only inside assigned territory; outside-territory activation requires Owner approval and commission may be denied.
- **REQ-115:** Commission is earned only on collected and cleared money, never on activation alone. Default suggestion: 50 percent after first payment clears, remaining 50 percent after the third monthly payment.
- **REQ-116:** Clawback: subscriber churn or default within 90 days reverses commission. Fake or duplicate subscriber reverses 100 percent commission; repeat offence terminates the reseller.
- **REQ-117:** Reseller outstanding cash limit default PKR 30,000; collections not deposited within 48 hours freeze new sales.
- **REQ-118:** Reseller default rate above 15 percent within 90 days holds commission pending Owner review.
- **REQ-119:** Monthly reseller statement shows sales, collections, defaults, commission earned, clawbacks and net payable. Billing prepares, Owner approves, Auditor spot-checks 10 percent. Reseller cannot approve own statement.
- **REQ-120:** Reseller login is a tenant-owner workspace for own leads, subscribers, invoices, payments, service actions, tickets, allocated inventory, wallet, commission and reports. It contains no main-company customer, setting, staff, upstream-cost or other-reseller data. Prepaid wallet and postpaid settlement models are both supported under Main Owner configuration.
- **REQ-121:** Account-sharing suspicion (multiple MACs, usage above twice package-area average for 7 days) creates a field-verification task; high usage alone is never treated as proof or automatic penalty.

### 11.2 Tenant Isolation Enforcement

- **REQ-162:** Tenant isolation is implemented in the data-access layer, not only in screens. Every customer-scoped query, update, report, export, file access, notification and background job includes the authenticated tenant scope; direct object references are rechecked on every request.
- **REQ-163:** Global uniqueness checks that must span tenants, including Internet ID, router serial/MAC, NIC connection limit and online-payment TID/vTID, return only a generic conflict to the reseller. They must not reveal the other tenant, customer name, contact, package, balance or payment.
- **REQ-164:** A reseller cannot infer another tenant's business from dashboard totals, report filters, invoice/receipt sequences, search suggestions, error messages, notification templates, shared outage lists or exported file names. Tenant-visible numbering and aggregates are scoped accordingly.
- **REQ-165:** Reseller API keys, webhooks, sessions and password-reset tokens are bound to one tenant and one account. Changing a tenant, subscriber, invoice or payment identifier in a request cannot move the session into MAIN or another reseller tenant.
- **REQ-166:** Support access into a reseller tenant by main-company staff uses the staff member's own account and role, is time-bound where it is exceptional, and is visible in the tenant audit view. Shared reseller passwords and silent impersonation are prohibited.
- **REQ-167:** Backups, restores, data exports and analytics extracts preserve tenant boundaries. A reseller export contains own-tenant records only; restoring one tenant must not overwrite, expose or resurrect another tenant's records.

### 11.3 Reseller Operations and Limits

- **REQ-168:** Within the own tenant, the reseller may manage leads, subscriber details, package assignment from the published catalogue, invoices, collections, receipts, reminders, complaints, installation/service requests and customer communication, subject to the same immutable-invoice, payment-verification, NIC-masking and audit rules as the main company.
- **REQ-169:** In self-managed mode, reseller billing and activation sub-roles remain separate, and activation/reactivation requires verified/cleared payment or sufficient prepaid wallet balance deducted atomically. A reseller-entered cash claim alone cannot activate service unless the Main Owner has enabled that mode with cash limits and reconciliation.
- **REQ-170:** In managed mode, main-company Billing and Activation Officers serve reseller customers under their normal non-collision roles, while the reseller retains own-tenant visibility and customer-operation rights that do not conflict with those roles.
- **REQ-171:** Reseller retail pricing, discounts and free/extension offers may consume only the reseller's margin inside Main Owner floor/ceiling and policy limits. They cannot reduce the amount owed to the main company, alter wholesale cost, or create an unapproved free connection.
- **REQ-172:** Reseller wallet, credit limit, cash limit, commission, clawback and settlement are calculated from own-tenant verified collections only. Pending, duplicate-blocked, reversed or chargeback payments earn no commission and do not increase available wallet balance.
- **REQ-173:** A reseller sees own-tenant margin only where the Main Owner enables it, calculated from the reseller's buying rate. Main-company wholesale cost, other resellers' rates, direct-customer revenue and company-wide margin are never shown.
- **REQ-174:** Territory, package catalogue, price floor/ceiling, cash/wallet limits, staff quota and enabled modules are assigned per reseller by the Main Owner. A reseller cannot widen its own territory, catalogue, limits, modules or staff permissions.

### 11.4 Transfer, Suspension and Exit

- **REQ-175:** On reseller suspension, new sales, activation and collection rights stop as configured, existing customers keep service under Main Owner control, and customer communication uses Main Owner-approved wording. Suspension never gives the reseller access to main-company recovery data.
- **REQ-176:** On reseller exit, the Main Owner receives a complete tenant handover pack: customers, balances, equipment, open tickets, wallet/commission settlement and audit history. The departing reseller receives only the settlement statement and any export the Main Owner approves; customer NIC bulk export is not an exit right.
- **REQ-177:** A customer who asks to move from a reseller to the main company or another reseller is transferred only under REQ-160. The reseller cannot block the Main Owner's decision by deleting, hiding or altering the customer, balance or equipment record.
- **REQ-178:** Sub-resellers are disabled by default. If the Main Owner enables them, each sub-reseller is a child tenant visible only to its parent reseller and the Main Owner; sibling sub-resellers remain isolated, and no child can exceed the parent tenant's territory, catalogue or limits.
- **REQ-179:** Monthly tenant-isolation review lists cross-tenant denial attempts, global-conflict checks, reseller exports, support access, transfers and suspended-tenant login attempts for Main Owner and Auditor review.


### 11.5 Reseller Screen Controls and Bandwidth Deal Pricing

- **REQ-265:** The Resellers screen supports Add Reseller and per-row Edit Details covering identity, contact, territory/areas, status and staff quota, with the REQ-221 request queue visible for approval. Editing a reseller never widens tenant scope silently: territory, quota or module changes are Owner-only, effective-dated and audit-logged.
- **REQ-266:** Reseller bandwidth deal pricing is complete and explicit per reseller: companies/packages covered, committed Mbps, purchase rate (per-Mbps or per-package), sale-price floor/ceiling, commission rule, wallet/cash limits and settlement cycle — everything that decides what the reseller pays and earns. Deal changes apply from their effective date only; statements already issued keep the pricing they were calculated under, and the reseller sees own deal terms read-only, never another reseller's or the main company's purchase prices.

## 12. Reports and Dashboards

### 12.1 Owner Dashboard

- Total, active, suspended, new, disconnected and terminated subscribers; package-wise, area-wise, company-wise and VLAN-wise counts.
- Monthly billed, collected, outstanding, overdue and advance balance; collection by staff, reseller, area and payment method.
- Company margin: revenue versus wholesale cost and capacity utilisation per company and VLAN; negative-margin VLAN highlighted.
- MRR, AR aging (0-7, 8-30, 31-60, 60+ days), churn, reconnections and package migration.
- Exceptions today: active-unpaid, RADIUS mismatch, cash variance, discounts, reversals, overrides, after-hours activity.
- Email alerts today: expiry reminders due in 2 days / 1 day / 4 hours, renewal emails sent, failed/bounced alerts needing action, missing-email subscribers.
### 12.2 Role Reports

- **REQ-122:** Reporting Officer can view all staff invoices and permitted business reports in view-only mode, with masked NIC and phone, and export only non-personal reports. Every export is logged.
- **REQ-123:** Auditor receives daily, weekly and monthly reconciliation packs defined in Section 14.4, plus exception and audit reports, read-only.
- **REQ-124:** Email-alert reports follow REQ-204 with masked recipients; reseller email reports contain own-tenant alerts only. Reseller reports and dashboards contain own-tenant customers, collections, outstanding, tickets, wallet and commission only. Billing Officer sees own collections and assigned area reports. Activation Officer sees own jobs and activation performance. Neither sees the other's money or technical control reports beyond need.
- **REQ-125:** Reports export to PDF/Excel/CSV with generation logging: who, when, filters, row count. Personal-data export follows Section 14.3 limits.
- **REQ-126:** Subscriber movement report must balance: opening active plus new minus terminated equals closing active. Revenue report must balance: opening outstanding plus issued minus collected minus credits/write-offs equals closing outstanding.


### 12.3 Clickable Dashboard Cards and Report Drill-Down

- **REQ-231:** The dashboard top cards are: New Subscribers Today, Expired Today Without Renewal, Active Subscribers, Inactive Subscribers and Pending TID (online payments awaiting TID/vTID verification). Counts are computed live for the signed-in user's role and tenant scope and labelled with the Asia/Karachi date they cover.
- **REQ-232:** Every dashboard card is clickable and opens the matching list already auto-filtered to exactly the records behind the count (today's new subscribers; today's expiries with no renewal; active; inactive; payments with pending TID), with the filter visible and removable. Card count and filtered list total must always agree; a mismatch is a defect, not a rounding choice.
- **REQ-233:** Expired Today Without Renewal counts subscriptions whose expiry falls today and which have no renewal, approved extension or verified payment covering a new period; renewing one removes it from the card and list immediately. Pending TID counts only unverified online payments, oldest first, and clears per payment as verification completes.
- **REQ-234:** Every report figure, row and chart segment is click-to-details: clicking opens the underlying records (subscribers, invoices, payments, tickets, alerts) with the report's filters applied, respecting role, tenant and masking rules. Drill-down never widens scope beyond what the report itself was allowed to show, and exports from a drill-down follow REQ-125.

## 13. Notifications and Customer Communication

### 13.1 General Notification Rules

- **REQ-127:** SMS/WhatsApp/email templates in English and Urdu for invoice issued, subscription-expiry reminder (2 days, 1 day and 4 hours before expiry), subscription renewal confirmation, due reminder, payment receipt, payment reversal, suspension warning, suspended, reactivated, package change, complaint received/resolved and outage notice.
- **REQ-128:** Receipt, reversal and renewal-confirmation messages are mandatory transactional messages and cannot be disabled by staff. NIC number is never included in any message.
- **REQ-129:** Reseller customer messages use Main Owner-approved templates and sender identity; a reseller cannot message MAIN or another reseller's customers. Message log per subscriber: template, channel, destination masked, status, provider reference and cost where applicable.
- **REQ-130:** Quiet-hours and frequency limits are configurable so reminders do not become spam; suspension, receipt, renewal-confirmation and the 4-hour expiry reminder are exempt from marketing limits. A quiet-hours delay must never move a reminder to after expiry.
- **REQ-131:** Phase 2 customer portal: own bill, payment, package, usage, ticket creation, email-alert preferences and service status, including payment while suspended through walled garden.

### 13.2 Email Expiry Reminders and Renewal Notification

The subscription expiry date/time is the single scheduling source. For every active subscription period the system creates three email reminders — at expiry minus 2 days, expiry minus 1 day and expiry minus 4 hours — and one renewal-confirmation email when the subscription is renewed. Worked timing: a subscription expiring 31 December 2026 at 11:59 PM Asia/Karachi is reminded on 29 December 11:59 PM, 30 December 11:59 PM and 31 December 7:59 PM; if it is renewed before expiry, the remaining reminders for the old expiry are cancelled and the renewal email confirms the new expiry.

| Email alert | Trigger | Default subject (English) | Must contain |
| --- | --- | --- | --- |
| Expiry reminder — 2 days | Expiry minus 48 hours | Your Flash Fiber subscription expires in 2 days | Name, Internet ID, package, expiry date/time, amount due, how to pay/renew, support contact |
| Expiry reminder — 1 day | Expiry minus 24 hours | Your Flash Fiber subscription expires tomorrow | Name, Internet ID, package, expiry date/time, amount due, how to pay/renew, support contact |
| Expiry reminder — 4 hours | Expiry minus 4 hours | Your Flash Fiber subscription expires in 4 hours | Name, Internet ID, package, exact expiry time, amount due, urgent renewal instruction, support contact |
| Renewal confirmation | Verified renewal payment / approved credit extends the period | Your Flash Fiber subscription is renewed | Name, Internet ID, package, amount paid and method, payment TID/receipt reference where applicable, old expiry, new expiry date/time, next reminder note |

- **REQ-192:** For every subscription period with a verified subscriber email address, the system automatically schedules three expiry-reminder emails at exactly expiry minus 2 days (48 hours), expiry minus 1 day (24 hours) and expiry minus 4 hours, in Asia/Karachi display time with UTC storage. No staff action is needed to create them.
- **REQ-193:** When a subscription is renewed — verified/cleared payment, approved credit/extension or wallet deduction extends the expiry — a renewal-confirmation email is queued in the same transaction as the renewal and sent immediately after commit. It states the package, amount and payment reference, previous expiry and new expiry date/time.
- **REQ-194:** Reminder scheduling follows the current expiry only. Renewal, extension, package change, suspension, termination, transfer between tenants or expiry correction cancels or reschedules every unsent reminder for the old expiry; a reminder for a superseded expiry is never sent.
- **REQ-195:** If a subscription is created, renewed or corrected inside a reminder window (such as activated 3 hours before expiry), only future reminders are scheduled; already-passed reminder points are recorded as skipped in the delivery log, never sent late as if they were on time. The 4-hour reminder is still sent if its time has not passed.
- **REQ-196:** Email templates are Owner-approved, versioned and bilingual (English and Urdu), with a plain-text part and an HTML part carrying Flash Fiber branding. Template variables are limited to subscriber name, Internet ID, package, expiry/new expiry, amount due/paid, invoice and payment reference, payment methods and support contact. NIC, PPPoE password, router credentials and full payment-account numbers are prohibited variables and blocked at template save.
- **REQ-197:** Each subscriber has an email-alert preference: expiry reminders on/off, language, and verified email address. Opt-out stops the 2-day, 1-day and 4-hour reminders only; renewal confirmation, receipt, reversal and suspension emails are transactional and continue while the subscription is active, and every email explains this difference. Opt-out and opt-in are recorded with source (portal, email link, staff-recorded customer request), timestamp and actor, and take effect for all unsent reminders.
- **REQ-198:** Every email alert has a permanent delivery-log record: tenant, subscriber, Internet ID, alert type, subscription period/expiry it belongs to, template version, recipient email masked, scheduled timestamp, queued timestamp, sent timestamp, provider message ID, status (Scheduled, Queued, Sent, Delivered, Bounced, Failed, Cancelled, Skipped, Opted Out), attempt count, last error and next retry time. The log is visible on the subscriber timeline and in the Email Alerts screen.
- **REQ-199:** Sending is idempotent with a unique idempotency key per tenant + subscriber + subscription period + alert type (and per renewal transaction for the renewal email). Scheduler re-runs, worker restarts, double clicks, queue redelivery and provider-webhook replays create no duplicate email; a duplicate attempt returns the original log record.
- **REQ-200:** Failed sends retry with backoff (such as 5 minutes, 30 minutes, 2 hours) up to an Owner-set maximum, but a retry must not send an expiry reminder after the subscription has been renewed or has expired; such a job is cancelled and logged instead. Hard bounce marks the email address unverified, alerts Billing, and falls back to SMS/WhatsApp where available.
- **REQ-201:** Email provider integration uses an authenticated sending domain (SPF, DKIM and DMARC configured) and a business sender identity, never a staff personal mailbox. Provider delivery/bounce/complaint webhooks update the delivery log idempotently; complaint or unsubscribe webhook applies the opt-out rule in REQ-197.
- **REQ-202:** Role control: Owner manages templates, sender identity, schedule and provider settings; Billing Officer views the queue/log for assigned scope and may resend a failed email (logged, same idempotency key family, never a second copy of a delivered email); Activation Officer has no email-template or bulk-send rights; Auditor views the log read-only; Reporting Officer sees counts/summary only without recipient addresses. No role can bulk-email subscribers outside approved templates.
- **REQ-203:** Reseller isolation applies to email: a reseller sees delivery logs and may resend failed alerts only for own-tenant customers, using Main Owner-approved templates and sender identity. A reseller cannot change the 2-day/1-day/4-hour schedule, edit global templates, view another tenant's recipients, or email MAIN/other-reseller customers.
- **REQ-204:** Email-alert reporting shows, by day, tenant, alert type and template version: scheduled, sent, delivered, bounced, failed, cancelled, skipped and opted-out counts, plus renewal emails sent and renewals completed after each reminder stage, so the Owner can prove whether reminders reduce expiry/disconnection. Recipient addresses are masked in reports and exports.
- **REQ-205:** A subscriber with no email address, an unverified address or reminders opted out is never silently unreminded: the subscriber record shows the gap, Billing receives a missing-email worklist, and SMS/WhatsApp reminders continue under Section 13.1. Email failure never blocks payment, renewal or activation.


### 13.3 Email Screen Controls

- **REQ-267:** The Email Alerts screen has **Run Scheduler** and **Sender** controls at the top. Run Scheduler immediately runs the due-alert scheduler (2-day/1-day/4-hour reminders and queued renewal emails) on demand, showing how many alerts were queued, sent, skipped or cancelled, under the same idempotency rules as the automatic run (REQ-200, NFR-15) — a manual run can never duplicate an alert. Only Owner and permitted Billing roles can run it; every manual run is audit-logged.
- **REQ-268:** The Sender control at the top shows and (Owner only) edits the sending identity: sender name, sender email address, reply-to, provider and domain-authentication status (SPF/DKIM/DMARC, REQ-201). Changing the sender requires a test email to the Owner and takes effect for newly queued mail only; already-sent mail keeps the identity it was sent under in the delivery log.

## 14. Security, Privacy, Anti-Fraud and Audit

### 14.1 Account Security

- **REQ-132:** Unique staff ID, strong password, two-factor authentication for Owner and Auditor, session timeout, and login alerts. Five failed logins lock the account for 30 minutes.
- **REQ-133:** Router/RADIUS administrative credentials are held only by Owner and one named technical person. Billing, Reporting and Auditor have no device access.
- **REQ-134:** Staff exit: account disabled the same day, sessions revoked, and any shared technical passwords the person knew are rotated.
- **REQ-135:** Break-glass emergency access is sealed, triggers immediate Owner and Auditor notification, and expires in 4 hours.

### 14.2 Immutable Audit

- **REQ-136:** Every sensitive action writes an append-only audit record: timestamp, user, role, IP/device, subscriber, action, old value, new value, reason, approver and reference number.
- **REQ-137:** Audited actions include login, NIC reveal/export, payment, reversal, discount, write-off, activation, suspension, package/VLAN change, router change, extension, credit note, staff change, backup restore and Owner override.
- **REQ-138:** Audit logs cannot be updated or deleted by any application role including Owner. Daily hash-chain anchors each day to the previous day; the daily hash is sent to the Auditor so later tampering is detectable.
- **REQ-139:** Audit retention minimum 3 years; financial records retention configurable with 5 years suggested, subject to tax/legal advice.

### 14.3 Privacy and Export Control

- **REQ-140:** NIC encrypted at rest with separate key management; encryption in transit; encrypted backups; screen watermark with staff name and timestamp on sensitive pages.
- **REQ-141:** Bulk export disabled by default. Export above 100 records requires Owner approval and purpose; above 500 records also notifies Auditor. Export file is watermarked and download link expires in 24 hours.
- **REQ-142:** Viewing more than 100 subscriber profiles per day by a non-Auditor, or export attempts outside 8 AM-10 PM, alert the Owner.
- **REQ-143:** Data hosting location is an Owner decision recorded in the system; default assumption is Pakistan-hosted or on-premise until PTA/cloud position is confirmed in writing. Tenant-isolation security testing is part of release acceptance: authenticated reseller A must fail to read, modify, pay, activate, export or download reseller B and MAIN records by screen, API, direct ID, search, report filter, file link and background-job manipulation.

### 14.4 Reconciliation Packs

- Daily: cash recorded versus counted versus deposited (variance target PKR 0, alert above PKR 500); new activations versus first payments; active versus RADIUS authorised versus online; suspended online target 0; package/VLAN mismatch target 0 after 24 hours; discounts/reversals/extensions/overrides list.
- Weekly Auditor spot-checking: 5 percent of new activations, minimum 5, verified by customer call for name, address, package and amount paid; 10 payments verified against receipt message; NIC views/exports and after-hours logins reviewed; reseller deposits older than 48 hours listed.
- Monthly Owner plus Auditor sign-off: revenue reconciliation, subscriber movement, company/VLAN margin, commission payable, backup restore test, staff exception scorecard.

### 14.5 Audit Filters, Correction by Reversal Entry, Settings and Session Rules

- **REQ-269:** The Audit Trail screen filters by user, role, action, entity, date range and three one-click exception filters: Suspicious (after-hours activity, repeated failed logins, bulk profile views/exports, permission-denied attempts, overrides), Failed (failed logins, failed activations/payments/verifications, denied direct-URL/API access) and Double Operations (duplicate TID attempts, duplicate invoice/payment/activation attempts, double submission of the same form, scheduler/queue replays). Each filter shows count and records; Auditor and Owner see the full trail, resellers own-tenant actions only.
- **REQ-270:** Audit records are never edited or deleted in place, by any role including Owner. Correcting a wrong record is done only by appending a reversal/correction entry that references the original entry, states the corrected value and reason, and is itself hash-chained; the original stays visible with a reversed/corrected marker. Delete in the audit UI, where offered to the Owner, creates a tombstone reversal entry hiding the record from normal views while preserving it for Auditor/forensic view — the hash chain must verify end-to-end after every correction, reversal or tombstone, and chain verification is runnable on demand with the result logged.
- **REQ-271:** The same reversal-entry rule governs money and service corrections reached from Audit (payment reversal, make-unpaid REQ-249, activation reversal): the correcting entry links original, actor, checker, reason and affected invoice/subscriber, balances and RADIUS state are re-derived from entries, and no correction path exists that silently breaks the hash chain, rewrites history or leaves totals inconsistent. Daily hash anchors to the Auditor (REQ-138) continue unchanged.
- **REQ-272:** Settings is fully editable by the Owner: company profile, licence, tax, invoice numbering, templates, sender identity, merchant accounts, RADIUS/NAS integration, retention, session policy, backup schedule — and account credentials, including changing any username and resetting any password. Username changes keep the account's full history under the new name, old usernames are never reused, password changes force re-login on all sessions, and every settings/credential change is audit-logged with old and new value (passwords logged as changed, never in plain text).
- **REQ-273:** Sessions time out after 45 minutes of inactivity for every role including Owner and reseller staff. Activity means a genuine user action/request; a warning appears shortly before timeout, and on timeout the server invalidates the session and the next request requires sign-in again. The Owner may shorten the timeout in Settings but may not extend it beyond 45 minutes.
- **REQ-274:** Logout ends the session immediately on the server: the session token is invalidated server-side, cookies are cleared, and authenticated pages are served with no-store/no-cache headers so pressing the browser Back button after logout (or after timeout) shows the sign-in screen, never a cached logged-in page. Replaying the old session token, cookie or a copied authenticated URL after logout is denied and audit-logged.
- **REQ-275:** Passwords set at account creation (REQ-226), in Settings (REQ-272) or on reset follow the strength policy, are stored only as salted hashes, and are never displayed back, emailed or shown in any list. First sign-in forces a password change; Owner/Auditor two-factor (REQ-132) enrolment is part of account creation, not an afterthought.
- **REQ-276:** Settings changes that affect live behaviour (sender identity, templates, session timeout, tax, numbering) state their effective scope before saving (new records only versus immediate), require confirmation for destructive-scope changes, and can be reviewed in Audit with before/after values. No settings change can disable audit logging, tenant isolation, duplicate-TID prevention or the 45-minute maximum session timeout.

## 15. Compliance, Retention and Legal Requests

This section is a system-design requirement, not legal advice. Licence type, tax treatment, retention periods and disclosure duties must be verified against the signed licence, upstream contract and current PTA/FBR/provincial notifications before launch.

- **REQ-144:** Operator profile stores licence type, number, district/region, grant and expiry dates, commencement status, upstream dependency and permitted service area. Subscriber creation outside the licensed area warns or blocks per Owner policy. Licence renewal reminders fire 90, 60 and 30 days before expiry.
- **REQ-145:** Retention engine with configurable periods for session/RADIUS accounting logs, CGNAT public IP plus port-range plus timestamp logs, billing records, complaint records and audit logs. Legal-hold flag overrides deletion.
- **REQ-146:** Clock synchronisation by NTP is mandatory on servers, routers and NAS; timestamps stored in UTC and displayed in Asia/Karachi.
- **REQ-147:** Legal-request register is restricted to Owner and named legal contact: request received, authority/warrant verified, minimum data exported, export hash recorded, disclosure audit-logged. Routine staff and resellers have no access to the legal-request register; a reseller is informed only where the Main Owner/legal contact decides disclosure is lawful and necessary. The system provides no content-interception feature.
- **REQ-148:** Tax engine is configurable by province, service type and customer type: tax-inclusive or exclusive pricing, separate invoice lines for base, sales tax/FED, advance tax, installation, CPE and static IP, operator NTN/STRN/provincial registration, and withholding-by-customer reconciliation for business clients. Rates are never hard-coded.
- **REQ-149:** FBR digital invoicing integration is design-ready (invoice number, QR, integrator API) and activates only if confirmed applicable to the operator.

## 16. Non-Functional Requirements

| ID | Requirement | Measure |
| --- | --- | --- |
| NFR-01 | Subscriber search response | Under 1 second for name/Internet ID/phone search at 50,000 subscribers |
| NFR-02 | Invoice generation run | 10,000 invoices generated under 10 minutes without blocking counter work |
| NFR-03 | RADIUS reconciliation | Every 15 minutes; unknown online user alerted within 15 minutes |
| NFR-04 | Availability of billing/activation | 99.5 percent monthly excluding planned maintenance; offline cash mode during outage |
| NFR-05 | Backup | Daily automated encrypted backup, weekly off-site copy, monthly restore test; no successful backup for 48 hours is critical |
| NFR-06 | Recovery | RPO maximum 24 hours, RTO maximum 4 hours for core billing/activation |
| NFR-07 | Security | TLS in transit, encryption at rest for NIC and backups, 2FA Owner/Auditor, lockout after 5 failures |
| NFR-08 | Audit integrity | Append-only log, daily hash-chain, tamper detection test passes |
| NFR-09 | Usability | Counter tasks (payment, receipt, activation job) completable in under 2 minutes by trained staff; Urdu labels for customer messages |
| NFR-10 | Scalability | Design target 50,000 subscribers, 200 main-staff accounts plus reseller tenants and their staff, multiple NAS/areas without redesign |
| NFR-11 | Data retention | Configurable retention with legal hold; deletion job reports what was deleted and what was held |
| NFR-12 | Offline operation | Cash collection and receipt printing continue offline; sync within 24 hours; duplicate posting prevented |
| NFR-13 | Tenant isolation | 100 percent of cross-tenant access tests denied without record-existence leakage; tenant scope enforced server-side on every customer-scoped operation |
| NFR-14 | Payment duplicate prevention | Exact duplicate TID/vTID blocked in 100 percent of tests across invoices, subscribers and tenants; repeated webhook/replay creates zero duplicate receipts or credits |
| NFR-15 | Email alert timeliness and uniqueness | 2-day, 1-day and 4-hour reminders queued within 5 minutes of their scheduled time; renewal email queued in the renewal transaction; zero duplicate emails in scheduler-restart, queue-redelivery and webhook-replay tests |

## 17. Business Rules

- BR-01: No activation without cleared first payment or Owner credit exception expiring in 24 hours.
- BR-02: Billing never activates; Activation never records money; Auditor never edits; Reporting never changes; Owner never deletes.
- BR-03: One NIC maximum 2 active connections by default; third requires Owner approval.
- BR-04: Router serial and MAC unique among active subscribers.
- BR-05: Package determines company, VLAN, RADIUS profile and price; staff never type speed/VLAN per subscriber.
- BR-06: Issued invoices and recorded payments are immutable; corrections are linked reversal/credit entries with customer notification.
- BR-07: Suspension must disconnect the live session; reactivation requires payment or approved plan.
- BR-08: Discount, reversal, write-off and commission require maker-checker approval within policy limits.
- BR-09: Commission is earned only on collected and cleared money and is clawed back on 90-day default.
- BR-10: Special packages are sold only on measurable network features, never guaranteed platform performance.
- BR-11: NIC is masked by default, encrypted at rest, and never sent by SMS/WhatsApp or printed in full.
- BR-12: Every exception expires automatically; permanent silent exceptions are prohibited.
- BR-13: A reseller is owner inside the reseller tenant only; main-company data, settings, staff, direct customers and other resellers are outside that ownership.
- BR-14: Tenant scope comes from the authenticated account and is enforced server-side; client-supplied IDs never grant cross-tenant access.
- BR-15: Customer transfer between tenants requires Main Owner approval and settlement; history is preserved and losing-tenant access ends.
- BR-16: Cash is identified by receipt serial and received timestamp; online payment is identified by provider, merchant account, payment timestamp and TID/vTID.
- BR-17: One TID/vTID settles one payment only, across all invoices and tenants; only verified/cleared online money counts as collected.
- BR-18: Every subscription period gets email reminders 2 days, 1 day and 4 hours before expiry, and every renewal gets a confirmation email; a superseded expiry never receives a reminder.
- BR-19: Opt-out stops expiry reminders only; renewal, receipt, reversal and suspension emails are transactional. One alert event sends one email — retries and replays never duplicate.
## 18. Use Cases

| ID | Use case | Main actor | Success result |
| --- | --- | --- | --- |
| UC-01 | Register subscriber | Billing | Draft subscriber with duplicate checks passed, NIC masked |
| UC-02 | Install and activate | Activation | Router assigned, RADIUS active, customer notified, speed test recorded |
| UC-03 | Issue monthly invoices | System/Billing | Invoices issued, reminders queued, totals reconciled |
| UC-04 | Collect cash payment | Billing | Receipt generated and messaged, balance updated, cash closing updated |
| UC-05 | Auto-suspend unpaid | System | Session kicked, status suspended, customer notified |
| UC-06 | Reactivate after payment | Activation/System | Payment verified, session restored on correct VLAN/profile |
| UC-07 | Change package | Billing + Activation | Difference billed/paid, VLAN/profile moved, mismatch tracked to zero |
| UC-08 | Replace router | Activation | Old serial retired, new serial unique, history preserved |
| UC-09 | Handle complaint/outage | Activation/Owner | Ticket resolved within SLA or outage credit applied by policy |
| UC-10 | Audit exceptions | Auditor | Daily pack reviewed, exceptions assigned, no record edited by Auditor |
| UC-11 | View staff invoices | Reporting | All staff invoices visible view-only, NIC hidden |
| UC-12 | Reseller sale and commission | Reseller/Billing/Owner | Commission only after cleared collection, clawback rule armed |
| UC-13 | Reseller runs own tenant | Reseller | Own customers, invoices, service and reports managed; MAIN and other resellers invisible |
| UC-14 | Cross-tenant access attempt | Reseller A | Access to MAIN/reseller B record denied without existence leakage and audit-logged |
| UC-15 | Verify online payment | Billing/System | TID/vTID, amount, merchant account and timestamp matched; invoice cleared once |
| UC-16 | Duplicate TID attempt | Billing/Reseller/System | Second use blocked globally, no other-tenant detail revealed, exception created |
| UC-17 | Expiry reminders | System | Emails sent 2 days, 1 day and 4 hours before expiry, each logged once with delivery status |
| UC-18 | Renew subscription | Billing/System | Period extended after verified payment, old reminders cancelled, renewal-confirmation email sent with new expiry |
| UC-19 | Opt out of reminders | Subscriber/Billing | Future expiry reminders stopped and logged; renewal/receipt emails continue as transactional |
| UC-20 | Email delivery failure | System/Billing | Retry with backoff, bounce marks address unverified, SMS/WhatsApp fallback, no duplicate on retry |

## 19. Acceptance Gates and Evil Test Cases

The system is not accepted for live money or live subscribers until every test below passes in a fresh installation with seeded test data in a staging copy, and the Owner has signed the decisions in Section 22.

- Billing Officer tries to activate an unpaid user: blocked.
- Activation Officer tries to record a payment: blocked.
- Same user creates and approves a discount: blocked.
- Third active connection on one NIC: blocked pending Owner.
- Duplicate router serial or MAC activation: blocked.
- Customer billed 10 Mbps but provisioned 100 Mbps: detected within 15 minutes, reported, corrected or escalated within 24 hours.
- Suspended user logs in through RADIUS: session kicked within 15 minutes.
- Payment reversal without Owner approval or customer message: blocked.
- Reporting Officer tries to view NIC or bulk-export invoices: blocked and logged.
- Owner tries to delete a payment or audit log: blocked.
- Missing offline receipt number: Auditor exception created.
- Locked month invoice edit attempt: blocked; credit note required.
- Reseller commission claim on unpaid or fake subscriber: commission PKR 0.
- Old backup restored: terminated and suspended users do not come back online.
- Cash variance PKR 501 at day close: Owner and Auditor alert with explanation workflow.
- Unknown PPPoE user online: alert within 15 minutes and auto-disable path proven.
- Package change moves VLAN/profile and billing together; mismatch report returns to zero.
- Daily reconciliation balances to PKR 0 and subscriber movement balances exactly.
- Reseller A opens, edits, pays, activates, exports or downloads a MAIN customer by changing the subscriber/invoice ID: denied, existence not confirmed, attempt logged.
- Reseller A searches by reseller B customer name, phone, Internet ID or router serial: no result and no count leakage.
- Reseller A dashboard/report/export totals include reseller B or MAIN customers: test fails; totals must be own tenant only.
- Reseller tries to change package speed, VLAN, upstream company, wholesale cost, tax, licence, main staff or another reseller's territory/commission: blocked.
- Reseller staff account is used to access main-company staff list or another reseller's staff: blocked.
- Reseller approves own commission statement, reversal, refund, write-off or same-account discount: blocked.
- Reseller activates own customer with pending/unverified online payment, insufficient wallet or failed NIC/router gate: blocked.
- Transferred customer remains visible or editable by the losing reseller after effective transfer time: test fails.
- Suspended/terminated reseller or reseller-staff login, API key or old session still works: test fails.
- Same JazzCash/Easypaisa/Raast/bank TID/vTID entered for a second invoice, subscriber or reseller tenant: duplicate blocked, no first-customer detail revealed.
- Same TID/vTID with different spaces, hyphens or letter case: normalised and blocked as duplicate.
- Online payment screenshot with fake or mismatched TID, amount or merchant account: stays pending/rejected, service not reactivated, commission not earned.
- Repeated payment webhook, double click and offline-sync replay: one payment, one receipt, one credit and one reactivation only.
- Reversed/chargeback TID/vTID reused on another invoice: blocked permanently.
- Cash payment given a fake TID, or online payment recorded as cash to bypass verification: exception created and reconciliation fails until corrected.
- Subscription expiring in 48 hours, 24 hours and 4 hours: exactly one reminder email at each point, correct expiry time and amount, delivery log shows scheduled/sent/provider ID.
- Subscriber renews after the 2-day reminder: 1-day and 4-hour reminders for the old expiry are cancelled, renewal-confirmation email shows the new expiry, and reminders are rescheduled from the new expiry.
- Scheduler run twice, worker restarted mid-send and provider webhook replayed: still one email per reminder/renewal event, no duplicates in the log.
- Subscriber opts out after the 2-day reminder: 1-day and 4-hour reminders are not sent, but the renewal-confirmation email is still sent and the opt-out source/time is logged.
- Email hard-bounces: address marked unverified, Billing worklist entry created, SMS/WhatsApp fallback used, payment/renewal not blocked.
- Retry of a failed 4-hour reminder after renewal or after expiry: job cancelled and logged, stale reminder never delivered.
- Reseller views or resends email alerts for MAIN/another reseller customer, or edits the global template/schedule: blocked without recipient leakage.
- Template containing NIC, PPPoE password or full account number variable: save blocked.
- Billing Officer sidebar, search, badges and direct URL contain no Activation, Companies, Staff, Settings or Audit section: hidden and server-denied, attempt logged.
- Activation Officer opens Billing/Payments by direct URL or API: denied, no invoice or TID data returned.
- Reporting Officer sidebar shows view-only sections only; NIC, edit, export-without-approval and Settings are absent and denied.
- Reseller sidebar shows own-tenant sections only; Companies, Packages configuration, MAIN Staff/Settings/Audit and other resellers are absent, and badge counts include own tenant only.
- Lead converted to subscriber without NIC, unique router serial or cleared first payment: blocked at the same gates as direct activation.
- Installation job marked complete with missing speed-test/router-scan checklist item: blocked.
- Same router serial/MAC issued to a second active subscriber from Inventory: blocked; write-off without Owner approval: blocked.
- Billing Officer closes a technical complaint, or Activation closes a billing complaint, without logged reassignment: blocked.
- Settings change (tax, template, merchant account, retention) by any non-Owner, or secret value displayed back after save: blocked.
- Restore from Settings brings a suspended/terminated user online before reconciliation: test fails.

v1.4 page-model evil tests (all must pass):

- Homepage reselling request creates a pending request only: no login, tenant or customer exists until Owner approval; duplicate pending request from same contact is warned/merged.
- No screen, seed record or generated document contains a sample/demo/example label; sign-in screen shows no demo logins and no pre-filled credentials.
- Every dashboard/subscriber/payment card count equals its click-through filtered list total; expired-today-without-renewal and pending-TID cards clear immediately on renewal/verification.
- Lead flow has no standalone Convert button; Result dropdown offers exactly Convert to Subscriber, Unavailable Service, Customer Did Not Respond; survey popup requires a field worker selected from Staff and Roles.
- Purchase price is absent from every non-Owner screen, report, export, search and API response (Auditor margin reports excepted); sale price on invoice equals catalogue sale price.
- Advance checkout: Full equals total outstanding, Advance defaults to 0, entering advance/activating a package adds that package sale price as its own line, receipt itemises outstanding, package price and advance balance.
- Make-unpaid and payment Edit cannot be completed by the collector alone; original payment remains visible with its reversal/correction entry.
- Audit suspicious/failed/double filters return the planted test events; correction/reversal/tombstone keeps hash-chain verification green end-to-end; no role can update or delete an audit row in place.
- Each of the nine staff account types shows its own registration form; a Cashier account cannot reach activation controls and an Activation/Technician/Field Worker account cannot reach money controls, by screen or direct URL.
- Session: 45 minutes idle forces sign-in; logout then browser Back shows sign-in, never a cached logged-in page; replayed session token/cookie after logout is denied and logged.
- Inventory Issue to a field worker for a new customer (walk-in and subscriber) links device, worker and customer; one serial cannot be issued twice; holdings ageing lists uninstalled devices.
- Complaint resolution cannot close without technician/field worker, area and contact; Create Ticket and Declare Outage are reachable at the top of the screen.

## 20. Phased Delivery Roadmap

### 20.1 Phase 1 - Core Operations

- Owner, Billing, Activation, Auditor and Reporting roles with non-collision permissions.
- Tenant data model from day one: MAIN tenant plus isolated reseller tenants, server-side tenant scope and cross-tenant denial tests.
- Cash and online payment types with timestamp, TID/vTID verification and global duplicate-TID prevention.
- Companies/panels, packages 3-100 Mbps, special packages, VLAN registry.
- Subscribers with Internet ID, area, contact, package, NIC, router serial; duplicate controls.
- Invoicing, cash/manual wallet payments, receipts, arrears, discounts with approval, cash closing.
- Activation workflow, FreeRADIUS plus MikroTik PPPoE, suspension/reactivation, online session view, drift detection.
- Inventory/CPE assignment, basic complaints, SMS/WhatsApp reminders and receipts.
- Email alerts: 2-day, 1-day and 4-hour expiry reminders, renewal-confirmation email, bilingual templates, opt-out, delivery log and idempotent sending.
- Owner dashboard, staff collection, company/VLAN margin, outstanding and exception reports.
- Permission-filtered sidebar with 17 Owner sections and role subsets (Section 3.5), including Leads and Installations, Network Monitoring, Inventory and CPE, Complaints and Outages, and Settings and Backup screens.
- Immutable audit, encrypted backup and restore test.
### 20.2 Phase 2 - Automation and Growth

- 1Bill, Raast QR/request-to-pay, JazzCash/Easypaisa merchant automation and auto-reactivation.
- Customer portal with email-alert preferences and walled-garden payment while suspended.
- Hotspot vouchers and captive portal.
- Reseller tenant-owner login, reseller staff, wallet and commission automation on the Phase 1 tenant-isolation model.
- Advanced monitoring: upstream utilisation, node status, outage alerts, area incidents.
- Lead management, installation scheduling and field workflow.
- Accounting export and bank reconciliation.
### 20.3 Phase 3 - Advanced Network Operations

- TR-069/ACS CPE management and firmware campaigns.
- OLT/GPON provisioning, fiber-plant records, topology/maps and capacity planning.
- IPv6 prefix delegation and advanced IPAM.
- Multi-branch operation, QoE analytics and churn prediction.
- Full ERP/accounting only if separately justified.
### 20.4 Explicitly Excluded

- Custom RADIUS server built from scratch.
- Deep packet inspection, content interception, guaranteed application routing.
- IPTV/VoIP billing unless actually sold.
- Native mobile apps before web portal and payment automation are stable.
- Multi-ISP SaaS resale unless it becomes a separate business decision.
## 21. Research and Evil-Critic Cycle Log

### 21.1 Cycle 1 - Real ISP Software Research

Research: Splynx, Sonar, Powercode, Azotel SIMPLer, DMA Radius Manager, MikroTik User Manager, UISP and ISPCube all connect subscriber to package to invoice/payment to RADIUS/router enforcement, with CRM, ticketing, inventory, monitoring, IPAM, portal and API around that core. Critique: copying a foreign billing product would miss Pakistan cash collection, NIC sensitivity, dealer panels, load shedding and staff-collision fraud. Additions: company/panel model including Zalpro clarification, special Marketplace/Online-Working VLAN packages, cash closing, offline receipts, NIC masking, maker-checker and drift reconciliation.

### 21.2 Cycle 2 - Pakistan Operations Research

Research: PTA district licensing, dealer-versus-licensee risk, CNIC/KYC practice, PECA traffic-data retention, CTDISR security, provincial tax and advance tax ambiguity, JazzCash/Easypaisa/Raast/1Bill payments, GPON versus fixed wireless, MikroTik PPPoE/VLAN/CGNAT practice and upstream roles of Transworld, PTCL, Connect, Jazz and Zong. Critique: hard-coding licence fees, tax rates or retention periods would make the software wrong the day a notification changes, and treating Zalpro as bandwidth would corrupt margin reports. Additions: configurable licence/tax/retention engines, legal-request register, CGNAT log requirement, panel adapters, hosting-location decision and verification checklist before SRS freeze.

### 21.3 Cycle 3 - Evil Critic Fraud Analysis

Attack: billing plus activation collusion, cash skimming and lapping, fake activations, free internet for friends, duplicate NIC/router resale, package/VLAN mismatch, unpaid users kept online, router drift and old-backup resurrection, reversal/discount/write-off abuse, NIC data sale, owner single-point failure, offline paper fraud, month-end dispute editing and reseller fake sales. Additions: numeric thresholds throughout Sections 3, 6, 7, 8, 11 and 14, 15-minute RADIUS reconciliation, daily/weekly/monthly reconciliation packs, hash-chained audit, automatic exception expiry and the evil acceptance tests in Section 19.

### 21.4 Owner Correction - Reseller Tenant Ownership and Payment Verification

Correction: resellers have owner rights on their customers, not on the main company. Additions: MAIN/reseller tenant model, reseller permission matrix, server-side tenant isolation, reseller staff limits, published package catalogue with retail floor/ceiling, managed versus self-managed service mode, transfer/suspension/exit rules and cross-reseller evil tests. Payment clarification: cash and online payment types are separate; online payments require timestamp and TID/transaction ID (vTID), verification before clearing, and global duplicate-TID prevention across invoices and tenants.

### 21.5 Owner Addition - Email Expiry and Renewal Alerts

Addition: email reminders 2 days, 1 day and 4 hours before subscription expiration, plus an email notification on subscription renewal. Design rules added: expiry date/time as the single scheduling source, cancellation/rescheduling on renewal or correction, bilingual versioned templates with prohibited variables, reminder opt-out that never stops transactional renewal/receipt email, permanent delivery log, idempotency key per alert event so scheduler/queue/webhook replays cannot duplicate, retry backoff that never delivers a stale reminder, bounce handling with SMS/WhatsApp fallback, reseller tenant isolation on logs/templates, and evil tests for duplicate, stale, opted-out and cross-tenant alerts.

### 21.6 Owner Addition - Permission-Filtered Sidebar and Five Researched Screens

Addition: every screen must be reachable and visible, the sidebar must show only sections the signed-in user has permission for, and five researched screens are added to reach 17 Owner sidebar sections. Research: Splynx, Sonar, Powercode, Azotel SIMPLer and UISP console inventories (CRM/leads and scheduling, network monitoring/IPAM, inventory, ticketing/outages, settings/backup) mapped onto the existing non-collision roles. Additions: Section 3.5 navigation table with per-role subsets, REQ-206 to REQ-220, sidebar/search/badge/direct-URL evil tests, and design screens 14 to 18. Hiding a sidebar entry is never the security control; server-side denial and tenant scope remain authoritative.


### 21.7 Owner Page-by-Page Update - Operating Model, Roles and Session Rules

Update: the Owner reviewed the software page by page on 27 December 2026 and specified the operating model now consolidated in Section 23 (REQ-221 to REQ-280): homepage reseller request form, removal of every sample/demo/example label and of demo logins, clickable auto-filtering cards/boxes on Dashboard, Subscribers, Payments and Reports, subscriber filter row and Edit menu, lead stage flow without a standalone convert button, top-of-page Add/Issue/Create controls, Owner-only purchase price, billing search and advance-payment checkout, RADIUS/monitoring best practice from the Splynx/Sonar/UISP comparison, field-worker device issue, complaint resolution capture, reseller bandwidth-deal pricing, email scheduler/sender controls, audit exception filters with reversal-entry correction preserving the hash chain, nine staff account types with per-role registration forms, fully editable settings, and the 45-minute inactivity timeout with server-side logout invalidation. Critique applied while writing: delete actions (subscriber, lead, audit) are soft/reversal operations so the no-hard-deletion and hash-chain rules survive the new buttons; purchase-price hiding is enforced server-side, not by CSS; and Back-after-logout is specified as server invalidation plus no-store headers, not a browser trick.

## 22. Owner Decisions Required Before Build Freeze

- Licence position: PTA district licence, local loop, or dealer of which licensed upstream? Provide licence copy and upstream resale clause.
- Zalpro meaning: dealer panel, ISP software, or direct contract? Provide panel name and whether API access exists.
- Companies actually contracted today, wholesale cost per package, capacity and contract expiry for each.
- Retail package list with exact prices, installation fee, router rent/sale policy and tax-inclusive or tax-exclusive pricing.
- Tax registrations and adviser note: provincial sales tax/FED, advance tax collection responsibility, FBR digital invoicing applicability.
- Billing rhythm: invoice day, due day, grace days, suspension day, reconnection fee, extension policy.
- VLAN plan confirmation with the network engineer: VLAN IDs per package type/company/area and IP pools.
- Payment merchant accounts: JazzCash, Easypaisa, Raast, 1Bill aggregator, bank account in business name.
- Hosting decision: on-premise, Pakistan cloud, or foreign cloud with written compliance confirmation.
- Staff list with one role each, reseller territories and commission rates, discount authority limits.
- Reseller model per reseller: managed or self-managed, package catalogue, retail price floor/ceiling, wallet/cash limits, staff quota, enabled modules and sub-reseller permission.
- Reseller exit/transfer policy: customer communication, balance and equipment settlement, commission cutoff and approved departing-reseller export.
- Online payment merchant accounts per provider, statement/API verification source, pending-payment expiry, duplicate-warning window and chargeback handling owner.
- Retention periods and legal-request owner; backup location and who holds recovery credentials.
- Email sending domain and provider, sender name/address, support email/phone shown in templates, English/Urdu template approval, and whether the 2-day/1-day/4-hour schedule is fixed for all packages or Owner-adjustable per package.

## 23. Consolidated Page-by-Page Operating Model (v1.4)

This section consolidates the Owner's 27 December 2026 page-by-page notes. The binding requirements live in the sections cited; this table is the acceptance checklist that every page behaves as specified, in one place.

| Page / area | Required behaviour | Requirements |
| --- | --- | --- |
| Homepage | Reseller request form: details, contact, estimated customers, area, optional description, Send Reselling Request | REQ-221, REQ-222 |
| Everywhere / Login | No sample/demo/example labels; real-mode look; login shows no demo logins | REQ-223, REQ-224 |
| Dashboard | Cards: new subscribers today, expired today without renewal, active, inactive, pending TID; all clickable, auto-filtering | REQ-231 to REQ-233 |
| Subscribers | Clickable boxes; filter row area/active/inactive/expiring soon/expired; search phone/NIC/name/area/Internet ID; per-row Edit menu (edit details, edit package, print invoice, delete user); + Create Subscriber popup with Cancel/Create | REQ-235 to REQ-238 |
| Leads | + Add Lead at top; survey popup takes field worker name; stage button New to Survey to Result with Delete beside it; no standalone convert button; Result dropdown: Convert to Subscriber / Unavailable Service / Customer Did Not Respond | REQ-239, REQ-240, REQ-227 |
| Packages | + Add Package and + Add VLAN at top; edit per package; purchase price Owner-only; sale price on invoices and everywhere | REQ-241 to REQ-244 |
| Companies | + Add Company at top; Mbps capacity and deal price captured; edit per company | REQ-245, REQ-246 |
| Billing | Left real-time hashing search (ID/name/everything) placed lower; pending amount; unpaid/paid bills with month/date/amount; make-unpaid with permission; print any invoice; advance checkout with selected user name, total outstanding, Full/Partial dropdown, advance default 0, activated package price added | REQ-247 to REQ-252 |
| Payments | Edit button changes status/details; top boxes clickable and auto-filtering | REQ-253 |
| Activation / RADIUS / Monitoring | Best-practice enforcement and monitoring per real ISP software comparison | REQ-254 to REQ-258 |
| Inventory | Issue and Add buttons at top; Android box/remotes/PowerBeam/LiteBeam/steel wire issued to field workers for new connections; select new customer and device; walk-in or subscriber | REQ-259 to REQ-261 |
| Complaints | Create Ticket and Declare Outage at top; resolve takes technician/field worker, area and contact; edit and status buttons | REQ-262 to REQ-264 |
| Resellers | Add/edit details; bandwidth deal pricing complete | REQ-265, REQ-266, REQ-228 |
| Email Alerts | Run Scheduler and Sender controls at top | REQ-267, REQ-268 |
| Reports | Everything click-to-details | REQ-234 |
| Audit Trail | Suspicious/failed/double-operation filters; edit/reverse/delete only by reversal entries preserving the hash chain | REQ-269 to REQ-271 |
| Staff and Roles | Create account: field worker, technician, cashier (billing), activation officer, network monitoring officer, inventory manager, auditor, owner, reseller; different registration form per role; field workers section; non-collision preserved | REQ-225 to REQ-230 |
| Settings | Everything editable including username/password | REQ-272, REQ-275, REQ-276 |
| Session | 45-minute inactivity timeout; logout ends session immediately; browser Back after logout must not show a logged-in page | REQ-273, REQ-274 |

- **REQ-277:** Consistent page pattern: primary create/action buttons sit at the top of their screen (+ Add Lead, + Add Package, + Add VLAN, + Add Company, + Create Subscriber, Issue, Add, Create Ticket, Declare Outage, Run Scheduler, Sender), summary boxes/cards are clickable and auto-filter, row actions live in a per-row Edit menu or Edit button, and create flows are popups with Cancel and a confirm action that never lose entered data on validation failure.
- **REQ-278:** Clickable-box pattern integrity: every clickable card/box count equals its auto-filtered list total for the same role, tenant and moment; filters applied by a click are visible, removable and combinable with search, and no click path widens data scope beyond the user's permission.
- **REQ-279:** No page in this consolidated model may reintroduce a removed control: no standalone lead Convert button, no demo/sample/example label, no demo login, no purchase price outside Owner/Auditor-reconciliation views, and no audit edit/delete that bypasses reversal entries. Acceptance testing (Section 19) checks for the absence of these controls as explicitly as for the presence of required ones.
- **REQ-280:** The v1.4 page model is role- and tenant-scoped end to end: the same page shows each role only its permitted controls (Section 3.5/3.6) and each reseller only own-tenant records, so a control visible to the Owner (purchase price, settings, audit correction) is absent — not merely disabled — for roles without that permission, with server-side denial behind the hiding.

## Appendix A. Starter Package Catalogue

Starter catalogue seeded at setup. The Owner edits every price to the real company-wise sale price before selling; purchase (cost) prices are Owner-only (REQ-243). Speeds follow the Owner requirement of 3 to 100 Mbps.

| Category | Speed | Starter sale price PKR/month | VLAN | Notes |
| --- | --- | --- | --- | --- |
| Home | 3 Mbps | 1,000 | 101 | Basic browsing |
| Home | 5 Mbps | 1,300 | 101 |  |
| Home | 10 Mbps | 1,800 | 101 |  |
| Home | 20 Mbps | 2,500 | 101 |  |
| Home | 30 Mbps | 3,200 | 101 |  |
| Home | 50 Mbps | 4,500 | 101 |  |
| Home | 100 Mbps | 7,000 | 101 |  |
| Facebook Marketplace Seller | 20/20 Mbps | 3,500 | 201 | Dedicated VLAN, priority QoS, high upload |
| Facebook Marketplace Seller | 50/50 Mbps | 6,000 | 201 | Optional static IP |
| Online Working | 20/20 Mbps | 4,000 | 202 | Low contention, priority support |
| Online Working | 50/50 Mbps | 7,000 | 202 | Optional backup upstream |
| Online Working | 100/100 Mbps | 11,000 | 202 | Static IP option |
| Business | 50 Mbps | 8,000 | 301 | Priority SLA |
| Business | 100 Mbps | 13,000 | 301 | Static IP, priority SLA |

## Appendix B. VLAN Plan

| VLAN | Purpose | IP pool | Policy |
| --- | --- | --- | --- |
| 101 | Home packages | 100.64.0.0/18 | Standard QoS |
| 201 | Facebook Marketplace Seller | 100.64.64.0/19 | Priority upload queue |
| 202 | Online Working | 100.64.96.0/19 | Low contention, priority support |
| 301 | Business / Static IP | Public/static pool | SLA, static IP |
| 401 | Hotspot / Voucher (Phase 2) | 10.50.0.0/18 | Captive portal, walled garden |
| 900 | Network management | 10.90.0.0/24 | Routers/OLT/switches only, no subscribers |
| Per company/area | Subdivision as network grows | Owner/engineer assigned | Duplicate VLAN on same router blocked |

## Appendix C. Core Data Dictionary

| Entity | Key fields |
| --- | --- |
| Company/Panel | name, type, contact, contract, wholesale packages, cost, capacity, VLAN range, status, expiry |
| Package | name, category, company, down/up speed, price, fees, FUP, VLAN, RADIUS profile, IP pool, effective dates |
| Subscriber | tenant owner (MAIN/reseller), Internet ID, name, NIC encrypted, mobile, WhatsApp, area, address, package, router serial/MAC, status, cycle date |
| Invoice | serial, subscriber, period, package snapshot, charges, tax lines, discount, arrears, total, due date, status |
| Payment | tenant, receipt serial, invoice, amount, payment type/channel, provider, merchant account, TID/vTID, RRN/authorisation code, payer masked, payment/recorded/verification timestamps, status, collector, verifier, reversal/chargeback link |
| Activation Job | subscriber, officer, checklist, router serial, speed test, result, timestamps |
| RADIUS Session | Internet ID, NAS, IP, MAC, start/stop, usage, disconnect reason |
| Inventory Item | serial, MAC, model, cost, warranty, location, condition, assigned subscriber |
| Ticket/Incident | number, category, priority, SLA, assignee, area/VLAN, resolution, credit link |
| Reseller Tenant | reseller, name, NIC, territory, mode, package catalogue, price floor/ceiling, staff quota, commission rule, cash/wallet limit, wallet, statement, status |
| Reseller Staff | tenant, account, sub-role, permissions, status, last login |
| Audit Log | timestamp, user, role, action, entity, old/new value, reason, approver, hash chain |
| Subscription Period | subscriber, tenant, package, start timestamp, expiry timestamp, status, renewal transaction reference |
| Email Alert Log | tenant, subscriber, alert type (expiry-2d / expiry-1d / expiry-4h / renewal), subscription period, template version, recipient masked, scheduled/queued/sent timestamps, provider message ID, status, attempts, last error, idempotency key |
| Reselling Request | applicant details, contact, estimated customers, area, optional description, status, reviewer, decision reason |
| Staff Account | role (field worker/technician/cashier/activation/network monitoring/inventory/auditor/owner/reseller), identity, role fields, username, status, last login |
| Field Worker Holding | field worker, device/material, quantity, customer/lead, job, issue date, install/return date, status |
| Audit Correction Entry | original entry reference, correction/reversal/tombstone type, corrected value, reason, actor, checker, hash chain |
| Email Preference | subscriber, verified email, reminders on/off, language, opt-out source/timestamp/actor |

## References

- Splynx ISP billing, RADIUS, CRM and comparison pages: https://splynx.com/compare/ and https://splynx.com/compare/sonar-vs-splynx/
- Sonar ISP platform and reporting: https://sonar.software/pricing and https://sonar.software/industries/fiber
- Azotel SIMPLer functional areas: https://wiki.azotel.com/simpler-functional-areas
- DMA Radius Manager manual: https://dmasoftlab.com/documents/user_manual.pdf
- MikroTik User Manager documentation: https://manual.mikrotik.com/docs/authentication-authorization-accounting/user-manager/
- Splynx Agents/Resellers module: https://wiki.splynx.com/addons_modules/agents
- Pakistan district ISP licence reporting and guides (verify against PTA): https://www.alnafytech.net/blog/how-to-start-an-isp-business-in-pakistan-2026-guide and https://staxo.systems/blog/how-to-start-an-internet-service-business-in-pakistan
- PECA 2016 Section 32 traffic data retention: https://statutes.pk/peca/32
- FBR digital invoicing FAQs: https://fbr.gov.pk/faqs/173967/173969
- Pakistan ISP payment methods, 1Bill and Raast: https://ezbill.pk/solutions/internet-service-providers/ and https://ezbill.pk/developers/
- MikroTik PPPoE/RADIUS practice: https://veloxiom.com/blog/mikrotik-radius-authentication-setup.html
- Email authentication (SPF/DKIM/DMARC) sender guidance: https://www.cloudflare.com/learning/email-security/dmarc-dkim-spf/
- PTA hotspot data retention reporting: https://fp.brecorder.com/2019/03/20190307452231/