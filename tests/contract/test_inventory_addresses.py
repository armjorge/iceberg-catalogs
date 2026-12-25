import re
from pathlib import Path

from catalog.check.classify import STEP1_IDS, object_id_for

ROOT = Path(__file__).resolve().parents[2]
INIT = ROOT / "infra" / "terraform" / "init"
DEPLOY = ROOT / "infra" / "terraform" / "deploy"
RESOURCE = re.compile(r'^resource\s+"([^"]+)"\s+"([^"]+)"', re.M)
INVENTORY = (ROOT / "specs" / "001-init-infrastructure" / "contracts" / "inventory-step1.md").read_text(
    encoding="utf-8"
)


def _addresses(folder: Path) -> list[str]:
    found = []
    for path in sorted(folder.glob("*.tf")):
        for kind, name in RESOURCE.findall(path.read_text(encoding="utf-8")):
            found.append(f"{kind}.{name}")
    return found


def test_every_inventory_id_except_glue_exists_in_terraform():
    addresses = _addresses(INIT) + _addresses(DEPLOY)
    mapped = {object_id_for(address) for address in addresses}
    for object_id in STEP1_IDS:
        assert f"`{object_id}`" in INVENTORY
        if object_id == "glue_catalog":
            assert "glue_catalog" not in mapped
            continue
        assert object_id in mapped, object_id


def test_every_terraform_address_maps_to_an_inventory_object():
    unknown = []
    for address in _addresses(INIT) + _addresses(DEPLOY):
        if object_id_for(address) is None:
            unknown.append(address)
    assert unknown == []


def test_glue_is_not_a_terraform_resource():
    text = "\n".join(path.read_text(encoding="utf-8") for path in DEPLOY.glob("*.tf"))
    assert "aws_glue_" not in text
    assert "aws_glue_catalog" not in text
