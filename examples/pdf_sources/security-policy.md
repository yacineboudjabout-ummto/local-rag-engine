---
title: Information Security Policy
author: Nimbus Security Team
subject: Policy
---

# Information Security Policy

This policy applies to all employees, contractors and systems of Nimbus. Exceptions are granted by the security team in writing and expire after six months at the latest.

## Access control

Access follows the principle of least privilege. People get the permissions that their current task needs and nothing in reserve. Managers review the permissions of their team every quarter and remove what is no longer used.

Administrative rights are never permanent. An engineer requests elevation, a colleague approves it, and the rights disappear on their own after four hours. All commands issued during that time are recorded.

Every account requires a hardware security key as second factor. Codes sent by text message are not accepted, because phone numbers can be hijacked.

## Passwords

Passwords must have at least 14 characters. We do not force regular changes, since that leads to weak and predictable variations. A password is changed only when there are signs that it has become known to others.

Shared credentials belong in the team vault. Storing them in chat messages, wikis or source code is a violation of this policy even if the repository is private.

## Encryption keys

Customer data is encrypted at rest with AES-256-GCM. Each object has its own data key, and data keys are wrapped by a master key that never leaves the hardware security module.

Master keys are rotated every 90 days. Rotation only wraps the data keys again and does not rewrite the stored objects, so it finishes within minutes and customers do not notice it.

Signing keys for software releases are held by three custodians in different countries. Two of the three have to be present to use them.

## Data classification

Information falls into four classes. Public information may be shared freely. Internal information is meant for employees. Confidential information, such as contracts and salaries, is limited to named groups. Restricted information covers customer content and encryption keys and may only be processed on production systems.

If a document has no label, treat it as confidential.

## Devices

Laptops use full disk encryption and lock after five minutes without activity. Security updates are installed within 7 days, or within 24 hours if the flaw is already being exploited.

Report a lost or stolen device immediately, at any hour, by calling the security hotline. The device is then wiped remotely. Nobody is punished for reporting a loss; hiding one is a serious matter.

## Vulnerability management

Findings are rated with CVSS. Critical vulnerabilities are fixed within 48 hours, high ones within 14 days and medium ones within 60 days. Dependencies are scanned with every build, and a build with a critical finding cannot be released.

External researchers can report problems through the bug bounty programme. Rewards range from 200 to 15,000 euros. We confirm every report within two working days and do not take legal action against people who follow the rules of the programme.

## Suppliers

Suppliers that handle confidential or restricted information are assessed before the contract is signed and once a year after that. A supplier has to inform us about a breach within 24 hours.

## Training

New employees complete the security course within their first two weeks. Simulated phishing messages are sent every month. People who click on one get a short explanation and no reprimand.
