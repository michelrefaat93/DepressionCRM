# 🔑 Push to GitHub with Personal Access Token

## Issue: Wrong Account Authentication

Git is trying to use `michelrefaat93` instead of `michealrefaat93-star`.

## Solution: Use Personal Access Token

### Step 1: Get Your Personal Access Token

1. Go to: https://github.com/settings/tokens
2. Click "Generate new token (classic)"
3. Fill in:
   - **Note**: "Depression CRM Upload"
   - **Expiration**: Choose duration (30 days, 60 days, etc.)
   - **Select scopes**: ✅ **repo** (full control of private repositories)
4. Click "Generate token"
5. **COPY THE TOKEN** (you won't see it again!)

### Step 2: Push Using Token

Open terminal in `depression-analysis-crm` folder and run:

```bash
git remote set-url origin https://YOUR_TOKEN@github.com/michealrefaat93-star/depression-analysis-crm.git
git push -u origin main
```

Replace `YOUR_TOKEN` with the token you copied.

### Alternative: Push with Token in Command

```bash
git push https://YOUR_TOKEN@github.com/michealrefaat93-star/depression-analysis-crm.git main
```

### Step 3: Set Remote Back (After Successful Push)

```bash
git remote set-url origin https://github.com/michealrefaat93-star/depression-analysis-crm.git
```

## 🎯 Quick Example

If your token is `ghp_abc123xyz`, run:

```bash
git remote set-url origin https://ghp_abc123xyz@github.com/michealrefaat93-star/depression-analysis-crm.git
git push -u origin main
```

## ✅ After Successful Push

Your repository will be live at:
**https://github.com/michealrefaat93-star/depression-analysis-crm**

---

**Get your token and run the commands above!**
