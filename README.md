![Firas Khalouaoui · DevSecOps and cloud security · Tunis, Tunisia. An rCTF host branches into Docker containers for Friendly CTF 2026, a 137-team event.](assets/profile-banner.png)

**[Projects](#-ls-projects) · [Entra ID guides](#-cat-entra-idmd) · [LinkedIn](https://www.linkedin.com/in/firas-khalwawi/) · [Medium](https://medium.com/@khalouaoui.firas.tn)**

I'm a computer science student at TEK-UP University and Technical Manager at SecuriNets TEK-UP, where I lead a team of 20+ members. I build Linux automation tools, run CTF infrastructure, and write about troubleshooting Azure and Microsoft Entra ID.

## `$ cat friendly-ctf.log`

**137 teams · 1 server · rCTF v2 + per-team Docker containers**

I deployed and operated Friendly CTF 2026 on a single host and maintained the event's challenge repository.

**[Event repository](https://github.com/Securinets-TEKUP/friendly-ctf-2026) · [Read the deployment write-up](https://medium.com/@khalouaoui.firas.tn/how-to-run-a-ctf-platform-and-per-team-docker-instances-on-a-single-server-3236850240c1)**

<details>
<summary>What happened when the host ran low on memory?</summary>

I traced the slowdown to memory pressure, capped each team at two concurrent instances to restore stability, and reviewed the incident from server logs after the event.

</details>

## `$ ls projects/`

| Project | What I built |
| :-- | :-- |
| [`linux-init`](https://github.com/sicksociety/linux-init) | Bash provisioning for Linux and WSL, with a ready-to-use forensics toolkit that includes Volatility and Chainsaw. |
| [`kodekloud-engineer`](https://github.com/sicksociety/kodekloud-engineer) | Bash automation for SSH key deployment and sudo setup across KodeKloud Engineer labs. |
| [`XP3D`](https://github.com/sicksociety/xp3d) | A CTFd theme with an interactive 3D CRT and a retro desktop for browsing challenges and standings. Deploys in CTFd without a build step. |

## `$ cat entra-id.md`

Microsoft Certified **Azure Administrator Associate (AZ-104)** and **Identity and Access Administrator Associate (SC-300)**.

Field guides from hands-on Entra ID labs:

- [Azure VM sign-in on Windows and Linux](https://medium.com/@khalouaoui.firas.tn/untangling-microsoft-entra-id-vm-sign-in-a-field-guide-with-twice-the-battle-scars-a589380d3161)
- [Self-service password reset](https://medium.com/@khalouaoui.firas.tn/untangling-microsoft-entra-id-sspr-a-field-guide-with-more-battle-scars-b56a2eba7f1b)
- [Multifactor authentication](https://medium.com/@khalouaoui.firas.tn/untangling-microsoft-entra-id-mfa-a-field-guide-with-battle-scars-ba645e29771d)
