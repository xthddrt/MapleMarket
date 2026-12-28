"""Create the central server on AWS Lightsail (once): an Ubuntu instance in Canada Central with a static
IP, HTTPS open, and daily automatic snapshots (the backups). Uses the AWS profile "maple".

    python deploy/provision_lightsail.py

Prints the server's IP and address. The SSH key is saved to ~/.ssh/maple-lightsail.pem (not in git).
Then: the push_server.py --setup command it prints.
"""
import os
import sys
import time

import boto3

PROFILE, REGION, ZONE = "maple", "ca-central-1", "ca-central-1a"
NAME, IP_NAME = "maple-market", "maple-market-ip"
BLUEPRINT = "ubuntu_24_04"
BUNDLE_PRICE = 12.0   # 2 GB RAM, 60 GB disk
SNAPSHOT_UTC = "09:00"   # 3 am Central Canada time
KEY = os.path.expanduser(os.path.join("~", ".ssh", "maple-lightsail.pem"))


def main():
    ls = boto3.Session(profile_name=PROFILE).client("lightsail", region_name=REGION)
    bundle = next(b["bundleId"] for b in ls.get_bundles()["bundles"]
                  if b["isActive"] and b["price"] == BUNDLE_PRICE and "LINUX_UNIX" in b.get("supportedPlatforms", [])
                  and b["bundleId"].startswith("small_") and "_ipv6" not in b["bundleId"])
    if not os.path.exists(KEY):
        key = ls.download_default_key_pair()
        os.makedirs(os.path.dirname(KEY), exist_ok=True)
        with open(KEY, "w") as f:
            f.write(key["privateKeyBase64"])
        os.chmod(KEY, 0o600)   # (Linux, macOS: ssh refuses a key others can read)
        print(f"SSH key saved to {KEY}")
    names = [i["name"] for i in ls.get_instances()["instances"]]
    if NAME not in names:
        print(f"creating {NAME} ({bundle}, {BLUEPRINT}) in {ZONE}...")
        ls.create_instances(instanceNames=[NAME], availabilityZone=ZONE, blueprintId=BLUEPRINT, bundleId=bundle,
                            tags=[{"key": "project", "value": "maple-market"}])
    while ls.get_instance(instanceName=NAME)["instance"]["state"]["name"] != "running":
        time.sleep(5)
    if IP_NAME not in [s["name"] for s in ls.get_static_ips()["staticIps"]]:
        ls.allocate_static_ip(staticIpName=IP_NAME)
    ip = ls.get_static_ip(staticIpName=IP_NAME)["staticIp"]
    if not ip.get("isAttached"):
        ls.attach_static_ip(staticIpName=IP_NAME, instanceName=NAME)
    ip = ls.get_static_ip(staticIpName=IP_NAME)["staticIp"]["ipAddress"]
    # SSH (22) and HTTP (80, for the HTTPS certificate) are open by default; add HTTPS.
    ls.open_instance_public_ports(portInfo={"fromPort": 443, "toPort": 443, "protocol": "tcp"}, instanceName=NAME)
    addons = ls.get_instance(instanceName=NAME)["instance"].get("addOns", [])
    if not any(a["name"] == "AutoSnapshot" and a["status"] == "Enabled" for a in addons):
        ls.enable_add_on(resourceName=NAME, addOnRequest={"addOnType": "AutoSnapshot",
                                                          "autoSnapshotAddOnRequest": {"snapshotTimeOfDay": SNAPSHOT_UTC}})
    host = ip.replace(".", "-") + ".sslip.io"
    print(f"server: {NAME}, IP {ip}, address https://{host}")
    print(f"next: python deploy/push_server.py --setup --host {ip}")


if __name__ == "__main__":
    sys.exit(main())
