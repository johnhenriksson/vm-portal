# vm-portal: getting started — narration

The narration of the getting-started video (`tour.py`). Each `##` section is one scene:
its id, then after `|` the chapter title shown above the portal (and listed as a YouTube
chapter). The text below it is what the voice says; tour.py clicks through the portal
while it plays. Edit the words freely; keep the ids, they tie the text to the clicks.
Write numbers and abbreviations as they should be spoken.

The voice is ElevenLabs' eleven_v3, which acts on audio tags in square brackets: [warmly],
[curious], [short pause], [chuckles] and so on. They shape the delivery and are never spoken,
and the subtitles leave them out. Dashes and ellipses make pauses too; use them sparingly.

## intro | vm-portal
[warmly] This is vm-portal. [short pause] A self-service portal for virtual machines, on Proxmox VE and VMware vSphere. Your users pick an image, a size and an address — and a few minutes later, they have a working VM. [confident] No tickets. No waiting for an admin. And no access to the hypervisor itself.

## intro-admin | vm-portal
[thoughtful] And you, as the admin? You decide what they can build. You define the images, build the templates with Packer, and set the IP pools and the limits. [short pause] The portal does the rest with OpenTofu — and keeps a full log of every job.

## intro-plan | What we'll do
[cheerfully] In this video, we start from nothing. We install the portal with Docker, connect it to a Proxmox VE cluster, build a first template, and create a VM from it. [short pause] Then we look at life after day one: Windows Server, users, HTTPS, and backups.

## needs | What you need
[matter-of-fact] You need three things. [short pause] A Linux host with Docker, close to your cluster. Proxmox VE 8 or 9 — we'll create an API token for the portal in a moment. And the installer ISO for the image you want to build, uploaded to an ISO storage on the cluster. [short pause] That's it.

## install | Install with Docker Compose
[confident] Installing is one command. Clone the repository, and run docker compose up. Compose pulls the released image — which is signed, so you can check exactly where it came from. On first start, the portal prints a one-time setup token to its log. Grab it with docker compose logs.

## install-why | Install with Docker Compose
[reassuring] That token makes sure nobody else on your network can claim the admin account before you do.

## setup | First run
Open the portal on port eighty-eighty. Paste the setup token, choose a username and a good password for the admin... [short pause] and you're in. [warmly] A short wizard now walks you through your first backend.

## token | A Proxmox API token
[seriously] Now, one thing worth knowing: the portal never uses a password for Proxmox. It signs in with an API token, with only the permissions it needs. On a node, create a user, a role with those privileges, and a token for that user. Give the role to both the user and the token. [short pause] [emphatic] The token secret is shown only once — so copy it now. The full list of privileges is in the documentation.

## backend | Connect Proxmox VE
Back in the wizard, pick Proxmox VE and give the backend a name. Then enter the server, the token ID and the secret. If your node uses Proxmox's own certificate, paste its fingerprint too — [firmly] the portal never turns certificate checks off. [short pause] Click Connect.

## placement | Connect Proxmox VE
[pleased] Once it's connected, the portal lists everything the token can see. Pick the node where templates are built, the storage for VM disks, the ISO storage, and the network bridge. A resource pool is optional — and so are more nodes for VMs.

## network | IP pool and SSH keys
Next up: the network. Give the portal a range of addresses it may hand out, plus the gateway and the DNS server. Your users can then pick a free static address — or just use DHCP. Add the SSH keys every VM should trust, like your team's admin key. [short pause] [satisfied] And that's the setup done.

## empty | IP pool and SSH keys
[lightly] The dashboard is empty for now. There's nothing to create a VM from yet... [short pause] so let's build a template.

## image | Build your first template
Under Images, you'll find the built-in image definitions: Ubuntu, Debian, Rocky Linux, and Windows Server. Each one is a Packer template that the portal runs for you. Open Debian, choose its installer ISO from the cluster's ISO storage, and save.

## build | Build your first template
[excited] Now — click Build template. Packer creates a VM, installs Debian unattended, adds Docker and cloud-init, and turns it into a template. [chuckles] A real build takes ten to fifteen minutes, so this is the sped-up version. You can follow every step live. [short pause] And when a newer build succeeds, the portal cleans up after itself: it deletes the oldest templates and keeps as many as you choose.

## create | Create a VM
[warmly] Now for the part your users will love. Click Create VM. Pick the image, a size, and how the VM gets its address. Find free IPs checks both the pool and the network — so two VMs never end up with the same address.

## create-go | Create a VM
Give it a name, and click Create VM. The portal runs OpenTofu, clones the template, and hands the VM its hostname, address and SSH keys through cloud-init. [short pause] You see every line of the log as it happens. [satisfied] No black boxes.

## vm | Day two
[curious] So what about day two? The VM's page has it all. Power it on, off, or restart it. Open the console, right in the browser. Resize CPUs, memory and disk. Choose whether it starts with its host after a power cut. [short pause] And add notes and an owner — so everyone knows what runs here, and who to ask.

## windows | Windows Server on Proxmox VE
[intrigued] And yes — Windows too. On Proxmox VE, the portal builds Windows Server 2025. You bring the Windows ISO and the VirtIO drivers ISO; the portal builds the template with an answer file, and installs Cloudbase-Init. When a user creates a Windows VM, they set the Administrator password... [short pause] and Cloudbase-Init does the rest on first boot.

## users | Users and roles
Users sign in with their own accounts. A user sees and manages their own VMs. An admin sees all of them, builds the templates, and manages the settings. [short pause] And every change lands in the audit log.

## https | HTTPS
[seriously] For anything beyond a lab, put the portal behind a reverse proxy with HTTPS. Then turn on HTTPS only — here, under Security — and the session cookie is never sent in the clear.

## backup | Backups
[thoughtful] Finally, backups. The portal's database and the OpenTofu state are how it knows which VM is which — so back them up. Download an encrypted backup right here, or schedule them to a share. And you can restore in the browser: the whole portal, or just a few VMs.

## outro | Get started
[warmly] And that's vm-portal. Self-service VMs on Proxmox VE and vSphere, from one container. [short pause] It's open source, under the Apache license. [cheerfully] Find the documentation and the install guide at vm-portal dot com. [short pause] Happy building.
