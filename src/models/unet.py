# U-Net damage segmentation model (4 classes, see src/core/damage.py)
import segmentation_models_pytorch as smp
import torch
import torch.nn as nn
import yaml

from src.models.checkpoint import config_without_pretrained, load_weights, require_weights_file

def load_config(config_path="configs/config.yaml"):
    with open(config_path) as f:
        return yaml.safe_load(f)

class DamageSegmentationModel(nn.Module):
    def __init__(self, config):
        super(DamageSegmentationModel, self).__init__()

        # Try to resolve in_channels dynamically from config
        if "model" in config:
            in_channels = config["model"].get("in_channels", 9)
            encoder_name = config["model"].get("encoder_name", "resnet50")
            encoder_weights = config["model"].get("encoder_weights", "imagenet")
        else:
            in_channels = config.get("in_channels", 9)
            encoder_name = config.get("encoder_name", "resnet50")
            encoder_weights = config.get("encoder_weights", "imagenet")

        # Creating U-Net model
        self.model = smp.Unet(
            encoder_name=encoder_name,
            encoder_weights=encoder_weights,
            in_channels=in_channels,
            classes=4,
            activation=None            
        )

    def forward(self, x):
        return self.model(x)  

def get_model(config):
    return DamageSegmentationModel(config)

def load_trained_model(checkpoint_path, config, device="cpu"):
    """Build the U-Net and load trained weights (bare or a training bundle)."""
    require_weights_file(checkpoint_path)
    model = get_model(config_without_pretrained(config))
    return load_weights(model, checkpoint_path, device)      

# TEST
if __name__ == "__main__":
    config = {
        "model": {
            "encoder_name": "resnet34",
            "encoder_weights": "imagenet",
            "in_channels": 9
        }
    }

    model = get_model(config)

    # Random input tensor (batch, channels, height, width)
    x = torch.randn(2, 9, 256, 256)

    # Forward pass
    output = model(x)

    print("Output shape:", output.shape)