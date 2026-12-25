from catalog.deploy.image import REPOSITORY, loader_image_uri, platform_for


def test_loader_image_fields():
    assert REPOSITORY == "iceberg-catalogs-loader"
    assert platform_for("x86_64") == "linux/amd64"
    assert platform_for("arm64") == "linux/arm64"
    uri = loader_image_uri("123456789012", "us-east-1", "v0.1.0")
    assert uri == "123456789012.dkr.ecr.us-east-1.amazonaws.com/iceberg-catalogs-loader:v0.1.0"
    assert uri.endswith(":v0.1.0")
