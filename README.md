# Flash Fiber ISP Management System

A complete management system for a Pakistan local internet service provider, controlled by one Owner. It manages upstream companies, internet packages from 3 Mbps to 100 Mbps, special packages for Facebook Marketplace sellers and online-working users, separate VLANs for different package types, subscribers, billing and collections, activation, routers, complaints, reseller tenants, email expiry/renewal alerts, reports and audit. Each reseller has owner rights over the reseller's own customers only — never over the main company, its settings or staff, direct customers, or other resellers.

> **Current stage: SRS v1.4 (280 requirements, 82 pages) + design + working software v1.1.0** (60/60 tests). Page-by-page Owner update applied: homepage reselling-request form, no sample/demo/example labels and no logins listed on the login page, clickable auto-filtering dashboard/subscriber/payment/report boxes, +Create Subscriber popup, lead survey field worker + Result dropdown, +Add Package/+Add VLAN/+Add Company with purchase price Owner-only and sale price everywhere, billing real-time hashing search + advance checkout, inventory issue to field workers/new/walk-in customers, complaints Create Ticket/Declare Outage on top, reseller bandwidth deal pricing, email Run Scheduler/Sender on top, audit suspicious/failed/double filters with correction entries, different registration form per role (field worker, technician, cashier, activation, network monitoring, inventory manager, auditor, owner, reseller), fully editable settings, 45-minute inactivity session, logout ends session immediately and browser Back after logout shows sign-in. RADIUS/payment-provider/email-without-SMTP remain simulated/manual adapters, labelled honestly; Windows double-click test pending. Owner decisions in SRS Section 22 (real prices, merchant accounts, SMTP, RADIUS credentials) still needed before live selling.

## Quick Start

Windows: double-click `RUN-Flash-Fiber.bat`, then open http://127.0.0.1:8017. See `START-HERE.txt`. Python 3.10+ only; standard library + SQLite, nothing to install.

> Security: starting accounts in `START-HERE.txt` are for first local setup only. Change every password before real use, or start empty with `FLASHFIBER_SEED=0` and create your own Owner account. Never commit `.env`, databases, backups, SMTP/RADIUS secrets, or customer data.

Repository contents: `app.py` and `flashfiber.py` (application), `tests/` (test suite), `docs/SRS.md` (280-requirement SRS), `START-HERE.txt`, and the Windows launcher.

## Table of Contents

- [Overview](#overview)
- [Staff Roles](#staff-roles)
- [Reseller Tenant Isolation](#reseller-tenant-isolation)
- [Payment Types and TID/vTID Verification](#payment-types-and-tidvtid-verification)
- [Email Alerts — Expiry Reminders and Renewal](#email-alerts--expiry-reminders-and-renewal)
- [Sidebar Navigation — 17 Permission-Filtered Sections](#sidebar-navigation--17-permission-filtered-sections)
- [Key Features](#key-features)
- [Companies and Packages](#companies-and-packages)
- [Subscribers](#subscribers)
- [Billing and Activation](#billing-and-activation)
- [Anti-Fraud Controls](#anti-fraud-controls)
- [Documents](#documents)
- [Phased Delivery](#phased-delivery)
- [Owner Decisions Required](#owner-decisions-required)
- [Document Standards](#document-standards)

## Overview

A local ISP loses money in three places: staff fraud, unpaid users kept online, and package/VLAN mismatch where the customer gets a faster package than he paid for. This system closes all three. Billing and activation are separated so no single staff member can take money and switch on internet. Every package is bound to a company, a VLAN and a RADIUS profile, so speed is never typed manually. RADIUS sessions are reconciled against paid subscribers every 15 minutes.

## Staff Roles

| Role | What they can do | Hard boundary |
|---|---|---|
| Owner | Everything: companies, packages, prices, VLANs, staff, approvals, reports | Fully audit-logged; cannot delete records or audit logs |
| Billing Officer | Invoices, payments, receipts, reminders, daily cash closing | Cannot activate/suspend or change package/VLAN/router |
| Activation Officer | Installation, router assignment, activation, suspension, reactivation | Cannot collect or record money or give discounts |
| Auditor | Read-only checking of money, activations, exceptions and audit | Cannot create, edit, correct, collect, activate or approve |
| Reporting Officer | View-only invoices of all staff and business reports | No changes; NIC never shown, phone masked |
| Reseller | Owner-level operation of own customers inside one isolated tenant | No main-company data/settings/staff, direct customers, other resellers, upstream cost or package/VLAN configuration |
| Reseller Staff | Delegated billing/activation/support/reporting inside one reseller tenant | Cannot exceed that tenant; billing/activation separation still applies |

No two roles collide: one primary role per account, maker is never checker, and every exception expires automatically.

## Reseller Tenant Isolation

The main company's direct customers form the MAIN tenant. Every reseller's customers form a separate tenant. Inside that tenant, the reseller can manage leads, subscribers, published-package assignment, invoices, collections, receipts, service actions when gates pass, complaints, allocated inventory, wallet/commission view and own reports. The reseller may set own-customer retail prices only inside the Main Owner floor and ceiling.

Outside the tenant, the reseller has no access to main-company data, settings, staff, upstream companies, wholesale costs, package/VLAN/RADIUS configuration, direct customers, other resellers or their customers. Tenant scope comes from the authenticated account and is enforced server-side on screens, APIs, search, counts, reports, exports, files, notifications and background jobs. Cross-tenant attempts are denied without revealing whether the record exists and are audit-logged. Customer transfer, reseller suspension and exit require Main Owner control and settlement; history is preserved.

## Payment Types and TID/vTID Verification

Payment types are cash and online. Cash is identified by sequential receipt serial, collector and received timestamp, and is controlled through daily cash closing. Online types include bank transfer/IBFT, JazzCash, Easypaisa, Raast, 1Bill, card and payment-gateway payments.

Every online payment records provider, receiving merchant/business account, amount, provider payment timestamp, system recorded timestamp, verification timestamp and TID/transaction ID (vTID), plus RRN/authorisation code and masked payer details where issued. Online money stays Pending Verification until provider API/webhook, bank/wallet statement, merchant portal or aggregator report matches provider, merchant account, TID/vTID, amount and timestamp. Only verified/cleared money clears an invoice, reactivates service or earns commission.

One normalised TID/vTID for a provider and merchant account settles one payment only — across all invoices, subscribers, MAIN and every reseller tenant. Exact duplicates are blocked without revealing the first customer or tenant. Repeated webhooks, double clicks and sync replays are idempotent. Reversed or chargeback TIDs remain permanently consumed and cannot be reused.

## Email Alerts — Expiry Reminders and Renewal

Every subscription period automatically schedules three email reminders from the expiry date/time: **2 days before (48 hours), 1 day before (24 hours) and 4 hours before expiration**. When the subscription is renewed after verified payment or approved credit, a **renewal-confirmation email** is sent immediately with the package, amount/payment reference, previous expiry and new expiry date/time.

- Bilingual English/Urdu, Owner-approved, versioned templates (HTML + plain text, Flash Fiber branding); NIC, PPPoE password and full account numbers can never be template variables
- Renewal, extension or expiry correction cancels unsent reminders for the old expiry and reschedules from the new expiry — no stale reminders
- Opt-out stops the 2-day/1-day/4-hour reminders only; renewal, receipt, reversal and suspension emails are transactional and still send
- Permanent delivery log per alert: scheduled/sent timestamps, masked recipient, template version, provider message ID, status (Scheduled/Sent/Delivered/Bounced/Failed/Cancelled/Skipped/Opted Out), attempts and error
- Idempotent sending: one alert event = one email. Scheduler re-runs, worker restarts, queue redelivery and provider-webhook replays create no duplicates
- Retry with backoff, hard-bounce handling with SMS/WhatsApp fallback, missing-email worklist for Billing; email failure never blocks payment or renewal
- Resellers see delivery logs for own-tenant customers only and cannot edit global templates or the reminder schedule
- Design: screen **13 — Email Alerts & Delivery Log** in Figma, requirements REQ-192 to REQ-205, use cases UC-17 to UC-20, business rules BR-18/BR-19, evil tests in SRS Section 19

## Sidebar Navigation — 17 Permission-Filtered Sections

The sidebar is generated from the signed-in account's permissions. A section the user cannot open is not rendered at all — no greyed entry, badge, search result or shortcut reveals it — and the server independently denies direct URL/API access (SRS Section 3.5, REQ-206 to REQ-220). Research basis: Splynx, Sonar, Powercode, Azotel SIMPLer and UISP console inventories mapped onto Flash Fiber's non-collision roles.

**Owner — all 17 sections:** Dashboard, Subscribers, Leads & Installations, Packages & VLANs, Companies & Upstream, Billing & Invoices, Payments & TID, Activation & RADIUS, Network Monitoring, Inventory & CPE, Complaints & Outages, Resellers, Email Alerts, Reports, Audit Trail, Staff & Roles, Settings & Backup.

| Role | Sidebar sections visible |
|---|---|
| Owner | 17 — everything |
| Billing Officer | 11 — Dashboard, Subscribers, Leads & Installations, Packages (prices), Billing & Invoices, Payments & TID, Inventory & CPE (view charges only), Complaints & Outages, Resellers (view settlements), Email Alerts, My Reports |
| Activation Officer | 9 — Dashboard, Subscribers, Leads & Installations, Packages & VLANs, Activation & RADIUS, Network Monitoring, Inventory & CPE, Complaints & Outages, Reports (my jobs) |
| Auditor | 17 — all sections, read-only |
| Reporting Officer | 7 — Dashboard, All Invoices (view), Payments (view), Complaint Counts, Reseller Summaries, Email Counts, Reports |
| Reseller | 16 — own-tenant sections only (My Dashboard, My Customers, My Leads, Packages catalogue, My Invoices, My Payments, Service Requests, My Service Status, My Allocated Stock, My Complaints, My Earnings, My Email Alerts, My Reports, My Activity, My Staff, My Profile); no Companies & Upstream, no main-company data |
| Customer | Separate portal navigation (bill, payments, package, complaints, email preferences, service status) — not counted in the 17 |

**Five new screens (researched):** Leads & Installations (pipeline, survey, install checklist, conversion gates), Network Monitoring (NAS/OLT/node status, online vs authorised, VLAN utilisation, drift alerts), Inventory & CPE (serial/MAC register, issue/return, faulty, low stock), Complaints & Outages (SLA ticket queue, area outage incidents), Settings & Backup (Owner-only configuration, encrypted backup, guarded restore).

## Key Features

- Packages from 3 Mbps to 100 Mbps, different packages and prices per company
- Special Facebook Marketplace Seller and Online Working packages on dedicated VLANs with higher upload, priority QoS, optional static IP and priority support
- Different VLAN for every package type, with a VLAN registry and mismatch detection
- Subscriber record: Internet ID, area, contact, package, NIC number, router serial number
- Monthly invoicing, partial/advance payments, arrears, receipts with QR, SMS/WhatsApp receipt
- Bank/JazzCash/Easypaisa/Raast/1Bill/card payments verified by TID/vTID before clearing
- Cash closing and daily reconciliation with variance alerts
- PPPoE/FreeRADIUS activation, auto-suspension for non-payment, reactivation after payment
- Router/ONT inventory by serial number and MAC, replacement tracking
- Complaints, area outages and SLA timers
- Reseller tenant isolation: owner rights on own customers only, no main-company/other-reseller access
- Cash and online payment types with timestamp, TID/vTID verification and global duplicate-TID prevention
- Email expiry reminders 2 days / 1 day / 4 hours before expiration + renewal-confirmation email, with templates, opt-out, delivery log and no-duplicate idempotent sending
- Permission-filtered sidebar: 17 Owner sections, permitted subset per role, hidden sections also server-denied
- Leads and installation pipeline with feasibility, scheduling and conversion gates
- Network monitoring: NAS/OLT/node health, online sessions, VLAN utilisation, drift alerts
- Inventory/CPE register by serial and MAC with issue/return and write-off control
- Complaints with SLA timers and area outage incident management
- Owner-only Settings and Backup with audit-logged changes and guarded restore
- Reseller territory, commission on verified collected money only, clawback on default
- Owner dashboard: subscribers, collection, outstanding, company/VLAN margin, exceptions
- Immutable hash-chained audit log and encrypted backup

## Companies and Packages

Companies include Zalpro, Transworld, PTCL, Connect, Jazz, Zong and future providers. Research note: Zalpro is modelled as a dealer/reseller panel or ISP software panel, not as a bandwidth provider, unless a direct contract proves otherwise. Each company has wholesale packages, cost, capacity, contract dates and margin reporting. The same speed under different companies is a separate sellable package at its own price.

Special packages are sold only on measurable features — VLAN separation, upload speed, QoS priority, static IP, support level. The system never promises guaranteed Facebook/Meta performance.

## Subscribers

Every connection has a unique Internet ID that is never reused. NIC is validated, encrypted and masked; one NIC holds maximum 2 active connections by default. Router serial and MAC must be unique among active subscribers. Duplicate NIC, phone, serial or MAC warnings fire before saving.

## Billing and Activation

Issued invoices and recorded payments cannot be edited or deleted; corrections are linked reversal or credit entries with customer notification. Discounts, reversals and write-offs need Owner approval within written limits. Activation requires verified NIC, unique router, assigned package/VLAN and cleared first payment. Renewal queues the confirmation email in the same transaction and cancels old-expiry reminders. Suspension disconnects the live session; reactivation requires payment or an Owner-approved plan.

## Anti-Fraud Controls

- Billing never activates; Activation never records money; Auditor never edits; Reporting never changes; Owner never deletes
- RADIUS reconciliation every 15 minutes: unknown online user alerted, suspended user kicked
- Daily cash reconciliation, variance above PKR 500 alerts Owner and Auditor
- Offline receipt number ranges; any missing receipt is an Auditor exception
- Package/VLAN mismatch report must return to zero within 24 hours
- Weekly Auditor sampling of new activations and payments
- Cross-reseller isolation and duplicate-TID evil acceptance tests must pass before live use (SRS Section 19)
- Email evil tests: duplicate scheduler/webhook replay, stale reminder after renewal, opt-out, bounce fallback and cross-tenant log access must pass (SRS Section 19)

## Documents

| File | Description |
|---|---|
| `docs/SRS.md` | Complete SRS v1.4 (Markdown, in this repo): 280 functional requirements, reseller tenant isolation, payment TID/vTID verification, email expiry/renewal alerts, 17-section permission-filtered sidebar, page-by-page Owner update (Section 23 checklist). The formatted PDF/DOCX editions are kept with the project deliverables, not in this repo. |

The SRS was built in 3 cycles: real ISP software research, Pakistan operations research, and evil-critic fraud analysis, each followed by critique and additions (SRS Section 21).

## Phased Delivery

- **Phase 1:** roles, MAIN/reseller tenant data model and isolation, companies/panels, packages and VLANs, subscribers, invoicing, cash/online payment TID verification, email expiry reminders (2 days/1 day/4 hours) and renewal notification with delivery log, RADIUS activation/suspension, inventory, complaints, reports, audit, backup
- **Phase 2:** 1Bill/Raast/JazzCash/Easypaisa automation, customer portal, hotspot vouchers, reseller tenant-owner login/staff/wallet, advanced monitoring
- **Phase 3:** TR-069 CPE management, OLT/GPON provisioning, topology/maps, IPv6, multi-branch

## Owner Decisions Required

Licence position and upstream contract, Zalpro panel meaning and API access, real company costs, exact package prices and tax treatment, billing rhythm, VLAN plan confirmation, payment merchant accounts, hosting location, staff list with one role each, reseller model/catalogue/price floor-ceiling/limits/commission and exit policy, online-payment merchant accounts and verification sources, email sending domain/provider and template approval, and retention periods. Full list: SRS Section 22.

## Document Standards

A4, 1-inch margins, Times New Roman 12pt body, 1.5 line spacing, numbered headings (16pt/14pt), page numbers bottom-centre, each main section starts on a new page, no blank pages, and table of contents headings match document headings exactly with verified page numbers.

## Design — Flash Fiber ISP (Figma)

- Figma: https://www.figma.com/design/u2bxR8jf3RtFLeWNxHCKn4/Flash-Fiber-ISP-Design-Prototype
- Brand board first: logo (bolt + fiber arcs), dark/light lockups, app icon, colour tokens (trust blue #2563EB, navy #0B1F3A, orange #EA580C), Inter typography, 28-icon set (24 px grid, 1.9 stroke, labelled in navigation).
- **18 screens + brand board (in Figma, linked above; exports are not included in this repo):** 00 Brand & Icon Set, 01 Owner Dashboard, 02 Packages & VLANs, 03 Subscribers, 04 Companies & Upstream, 05 Billing Officer, 06 Payments & TID Verification, 07 Activation Officer, 08 Auditor (read-only), 09 Reporting Officer (view-only invoices), 10 Reseller (own customers only), 11 Customer Portal, 12 Staff Roles & Non-Collision Matrix, 13 Email Alerts & Delivery Log, 14 Leads & Installations, 15 Network Monitoring, 16 Inventory & CPE, 17 Complaints & Outages, 18 Settings & Backup.
- **Sidebar shows only permitted sections:** Owner 17, Billing 11, Activation 9, Auditor 17 read-only, Reporting 7 view-only, Reseller 16 own-tenant (My … labels, no Companies & Upstream). Customer Portal keeps its own customer navigation.
- Screenshots inspected for clipping/overlap after export; sidebar icons recolored light on navy and lead-row text wrapping fixed, then re-exported.
- **v1.1.0 software screens** (dashboard, subscribers, leads, billing checkout, payments, inventory, complaints, resellers, email, staff, settings, homepage reseller request) were screenshot-exported and inspected during the build; the exports are kept with the project deliverables, not in this repo.
