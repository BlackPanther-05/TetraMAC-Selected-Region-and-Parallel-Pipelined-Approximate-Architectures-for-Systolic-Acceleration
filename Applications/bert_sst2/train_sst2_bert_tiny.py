import torch
from torch.utils.data import DataLoader
from datasets import load_dataset
from transformers import BertTokenizer, BertForSequenceClassification
from tqdm import tqdm
import numpy as np
import os

# -----------------------------
# Configuration
# -----------------------------
MODEL_NAME = "google/bert_uncased_L-6_H-128_A-2"   # ✅ ONLY CHANGE
MAX_LEN = 128
BATCH_SIZE = 32
LR = 2e-5
MAX_EPOCHS = 100

PATIENCE = 5          # early stop patience
MIN_DELTA = 1e-4      # minimum change to qualify as improvement

SAVE_DIR = "./bert_sst2_model"
PTH_PATH = os.path.join(SAVE_DIR, "bert_sst2_final.pth")

os.makedirs(SAVE_DIR, exist_ok=True)

device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

# -----------------------------
# Load Dataset
# -----------------------------
dataset = load_dataset("glue", "sst2")

tokenizer = BertTokenizer.from_pretrained(MODEL_NAME)

def tokenize_fn(batch):
    return tokenizer(
        batch["sentence"],
        truncation=True,
        padding="max_length",
        max_length=MAX_LEN
    )

dataset = dataset.map(tokenize_fn, batched=True)
dataset = dataset.remove_columns(["sentence", "idx"])
dataset.set_format("torch")

train_loader = DataLoader(dataset["train"], batch_size=BATCH_SIZE, shuffle=True)
val_loader   = DataLoader(dataset["validation"], batch_size=BATCH_SIZE)

# -----------------------------
# Model
# -----------------------------
model = BertForSequenceClassification.from_pretrained(
    MODEL_NAME,
    num_labels=2
)
model.to(device)

optimizer = torch.optim.AdamW(model.parameters(), lr=LR)
criterion = torch.nn.CrossEntropyLoss()

# -----------------------------
# Training with Early Stopping
# -----------------------------
best_val_loss = float("inf")
best_val_acc = 0.0
patience_counter = 0

print("\n🚀 Training Started\n")

for epoch in range(1, MAX_EPOCHS + 1):
    # -------- Train --------
    model.train()
    train_loss = 0.0

    for batch in tqdm(train_loader, desc=f"Epoch {epoch} [Train]"):
        optimizer.zero_grad()

        input_ids = batch["input_ids"].to(device)
        attention_mask = batch["attention_mask"].to(device)
        labels = batch["label"].to(device)

        outputs = model(
            input_ids=input_ids,
            attention_mask=attention_mask,
            labels=labels
        )

        loss = outputs.loss
        loss.backward()
        optimizer.step()

        train_loss += loss.item()

    train_loss /= len(train_loader)

    # -------- Validate --------
    model.eval()
    val_loss = 0.0
    correct = 0
    total = 0

    with torch.no_grad():
        for batch in tqdm(val_loader, desc=f"Epoch {epoch} [Val]"):
            input_ids = batch["input_ids"].to(device)
            attention_mask = batch["attention_mask"].to(device)
            labels = batch["label"].to(device)

            outputs = model(
                input_ids=input_ids,
                attention_mask=attention_mask,
                labels=labels
            )

            val_loss += outputs.loss.item()
            preds = torch.argmax(outputs.logits, dim=1)

            correct += (preds == labels).sum().item()
            total += labels.size(0)

    val_loss /= len(val_loader)
    val_acc = correct / total

    print(
        f"\nEpoch {epoch} Summary:"
        f"\n  Train Loss: {train_loss:.4f}"
        f"\n  Val Loss  : {val_loss:.4f}"
        f"\n  Val Acc   : {val_acc:.4f}\n"
    )

    # -------- Early Stopping Check --------
    improved = False

    if (best_val_loss - val_loss) > MIN_DELTA:
        best_val_loss = val_loss
        improved = True

    if (val_acc - best_val_acc) > MIN_DELTA:
        best_val_acc = val_acc
        improved = True

    if improved:
        patience_counter = 0
        torch.save(model.state_dict(), PTH_PATH)
    else:
        patience_counter += 1
        print(f"⚠️ No significant improvement ({patience_counter}/{PATIENCE})")

    if patience_counter >= PATIENCE:
        print("\n🛑 Early stopping triggered")
        break

# -----------------------------
# Final Report
# -----------------------------
print("\n✅ Training Finished")
print(f"🏆 Best Validation Accuracy: {best_val_acc:.4f}")
print(f"💾 Weights saved to: {PTH_PATH}")

