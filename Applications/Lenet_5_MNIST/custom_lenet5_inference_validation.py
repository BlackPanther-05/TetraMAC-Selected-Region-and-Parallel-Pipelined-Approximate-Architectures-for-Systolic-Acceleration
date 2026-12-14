import torch
from tqdm import tqdm
from torchvision import datasets, transforms
from torch.utils.data import DataLoader, Subset
from custom_conv2d import custom_conv2d
from custom_maxpool2d import custom_maxpool2d
from custom_relu import custom_relu
from custom_linear import custom_linear

device = torch.device("cuda")

class CustomLeNet5:
    def __init__(self, weight_file):
        state = torch.load(weight_file, map_location=device)
        for k, v in state.items():
            setattr(self, k.replace(".", "_"), v.to(device).contiguous())

    def forward(self, x, level):
        x = custom_relu(custom_conv2d(x, self.conv1_weight, self.conv1_bias, level=level))
        x = custom_maxpool2d(x)
        x = custom_relu(custom_conv2d(x, self.conv2_weight, self.conv2_bias, level=level))
        x = custom_maxpool2d(x)
        x = custom_relu(custom_conv2d(x, self.conv3_weight, self.conv3_bias, level=level))
        x = custom_maxpool2d(x)
        x = x.view(x.size(0), -1)
        x = custom_relu(custom_linear(x, self.fc1_weight, self.fc1_bias, level=level))
        x = custom_relu(custom_linear(x, self.fc2_weight, self.fc2_bias, level=level))
        return custom_linear(x, self.fc3_weight, self.fc3_bias, level=level)

# Model and Data
model = CustomLeNet5("lenet5_3conv_weights.pth")
transform = transforms.Compose([transforms.ToTensor(), transforms.Normalize((0.1307,), (0.3081,))])
dataset = datasets.MNIST(root="data", train=False, download=True, transform=transform)
val_loader = DataLoader(Subset(dataset, range(6000, 10000)), batch_size=256, shuffle=False)

print("Starting Validation for Approx-FP32...")

for level in range(6):
    correct, total = 0, 0
    print(f"\nEvaluating Approx-FP32 | Level {level}")
    with torch.no_grad():
        for images, labels in tqdm(val_loader):
            images, labels = images.to(device), labels.to(device)
            outputs = model.forward(images, level=level)
            preds = outputs.argmax(dim=1)
            correct += (preds == labels).sum().item()
            total += labels.size(0)
    print(f"Level {level} Accuracy: {100.0 * correct / total:.4f}%")
