# Alex Template for Building Multi-Agent AWS Applications

This directory contains guides for using the **Alex project as a template** to build your own production-ready multi-agent AI systems on AWS.

---

## 📚 Documentation

| Document | Purpose | When to Use |
|----------|---------|-------------|
| **QUICK_START.md** | Get running in 30 minutes | First-time setup, want to see it work fast |
| **TEMPLATE_IMPLEMENTATION_GUIDE.md** | Complete step-by-step implementation | Building a real project, need detailed guidance |
| **TEMPLATE_ALEX_KB.md** (from Alex) | Full pattern reference | Looking up specific patterns, understanding design decisions |

---

## 🎯 Quick Overview

### What is This?

The **Alex template** is a complete, production-tested architecture for building multi-agent AI systems. Instead of learning through 8 sequential guides (like the Alex course), you can use these patterns to **scaffold a new project quickly**.

### Alex Project vs Alex Template

| Aspect | Alex Project (Course) | Alex Template (This) |
|--------|----------------------|----------------------|
| **Purpose** | Educational - learn by building | Production - scaffold quickly |
| **Structure** | 8 sequential guides over 2 weeks | 7 phases you can customize |
| **Approach** | Step-by-step learning | Copy patterns, adapt to use case |
| **Time** | 16-20 hours (following all guides) | 2-4 hours (basic setup) |
| **Flexibility** | Fixed domain (financial planning) | Any domain (customer support, document analysis, etc.) |
| **Output** | Complete SaaS app (Alex) | Your custom multi-agent app |

### What You Get

✅ **Multi-Agent Orchestration** - Orchestrator + specialist pattern
✅ **Serverless Infrastructure** - Lambda, Aurora, SQS, S3
✅ **Production Patterns** - Database, testing, deployment
✅ **Cost Optimization** - S3 Vectors, serverless scaling
✅ **Development Tools** - Local testing, mocks, ARN sync
✅ **AWS Best Practices** - IAM, CloudWatch, Terraform

---

## 🚀 Getting Started

### Prerequisites

- AWS account with IAM user configured
- Docker Desktop (for Lambda packaging)
- Python 3.11+ with `uv` installed
- Node.js 18+ (if building frontend)
- Terraform 1.5+

### Choose Your Path

**Path 1: Quick Prototype (30 minutes)**
→ Start with **QUICK_START.md**
→ Get a working agent deployed to AWS
→ Test with real infrastructure
→ Expand from there

**Path 2: Production Application (2-4 hours)**
→ Start with **TEMPLATE_IMPLEMENTATION_GUIDE.md**
→ Follow all 7 phases
→ Build complete multi-agent system
→ Deploy with CI/CD

**Path 3: Learn by Exploring (self-paced)**
→ Clone the Alex project
→ Read through `/guides` 1-8
→ Follow the course structure
→ Learn AWS deeply

---

## 🏗️ Architecture at a Glance

```
User Request
    ↓
API Gateway (or direct Lambda invoke)
    ↓
SQS Queue
    ↓
Orchestrator Agent (Lambda)
    ├─→ Specialist Agent 1 (Lambda)
    ├─→ Specialist Agent 2 (Lambda)
    └─→ Specialist Agent N (Lambda)
         ↓
    Results → Aurora Database
         ↓
    Frontend (Next.js/Vite on S3+CloudFront)
```

**Key Services:**
- **Lambda**: Run agents serverlessly
- **Aurora Serverless v2**: PostgreSQL database with Data API
- **SQS**: Async job queue for orchestration
- **Bedrock**: LLM inference (Nova Pro)
- **S3 Vectors**: Cost-effective vector storage (optional)
- **SageMaker**: Embedding generation (optional)
- **CloudFront**: CDN for frontend

---

## 📖 How to Use This Template

### Step 1: Copy Template

```bash
# Copy the template to your new project
cp /path/to/alex/TEMPLATE_ALEX_KB.md ./CLAUDE.md
```

**Why CLAUDE.md?**
- Claude Code automatically reads `CLAUDE.md` as project documentation
- When you ask Claude Code for help, it uses patterns from this file
- Keeps your AI assistant aligned with your project architecture

### Step 2: Follow a Guide

Pick the guide that matches your goals:

```bash
# Quick prototype
cat QUICK_START.md

# Full implementation
cat TEMPLATE_IMPLEMENTATION_GUIDE.md

# Look up specific patterns
grep -n "Pattern:" TEMPLATE_ALEX_KB.md
```

### Step 3: Customize for Your Use Case

The template is **domain-agnostic**. Adapt it to your needs:

**Example: Customer Support Bot**
- 3 agents: Classifier, Responder, Escalator
- Database: tickets, responses, escalations
- No vector search needed

**Example: Document Analysis**
- 4 agents: Orchestrator, Ingester, Analyzer, Summarizer
- Database: documents, analyses
- S3 Vectors for RAG

**Example: Research Platform**
- 5 agents: Planner, Researcher, Analyzer, Visualizer, Reporter
- Database: users, research jobs, reports
- S3 Vectors + SageMaker embeddings

---

## 🎓 Learning Resources

### From Alex Project

**Architecture Docs:**
- `/guides/architecture.md` - System design
- `/guides/agent_architecture.md` - Agent patterns

**Implementation Guides:**
- `/guides/1_permissions.md` - IAM setup
- `/guides/2_sagemaker.md` - Embeddings endpoint
- `/guides/3_ingest.md` - Document ingestion
- `/guides/4_researcher.md` - Research agent
- `/guides/5_database.md` - Aurora setup
- `/guides/6_agents.md` - Multi-agent system
- `/guides/7_frontend.md` - Frontend deployment
- `/guides/8_enterprise.md` - Production features

**Reference Implementations:**
- `/backend/planner/` - Orchestrator agent
- `/backend/tagger/` - Classification agent
- `/backend/reporter/` - Analysis agent
- `/backend/charter/` - Visualization agent
- `/backend/retirement/` - Computation agent

### Key Patterns to Learn

1. **OpenAI Agents SDK Integration**
   - See any `/backend/*/agent.py`
   - Pattern: Model + Instructions + Tools

2. **Lambda Handler Pattern**
   - See any `/backend/*/lambda_handler.py`
   - Pattern: Parse input → Run agent → Return result

3. **Database Access (Aurora Data API)**
   - See `/backend/database/db.py`
   - Pattern: Shared library, no VPC needed

4. **Testing Strategy**
   - `test_simple.py` - Local with mocks
   - `test_full.py` - AWS deployment tests

5. **Terraform Modules**
   - Each `/terraform/*` directory is independent
   - Pattern: Local state, manual ARN passing

6. **Development Server**
   - `/kb_start.py` - Advanced with ARN sync
   - `/kb_start_vite.py` - Dual frontend support

---

## 💰 Cost Considerations

**Development costs (~$5-10/month):**
- Aurora Serverless v2: $0 (when scaled to 0) to $40/month (actively running)
- Lambda: $0 (free tier covers most development)
- SQS: $0 (free tier)
- CloudWatch: ~$5/month

**Cost Management:**

```bash
# Destroy database when not using (biggest savings)
cd terraform/2_core_infra
terraform destroy -target=aws_rds_cluster.main

# Recreate when needed
terraform apply

# IMPORTANT: ARN changes after recreate!
terraform output  # Copy new ARNs to .env
```

**See:** `/scripts/AWS_START_STOP/` for automated cost management utilities

---

## 🔧 Development Workflow

### Typical Daily Workflow

```bash
# 1. Start development server (syncs ARNs, starts frontend)
uv run kb_start.py

# 2. Develop agent locally
cd backend/my-agent
uv run test_simple.py  # Test with mocks

# 3. Package for Lambda
uv run package_docker.py  # Docker must be running!

# 4. Deploy to AWS
cd ../../terraform/3_agents
terraform apply

# 5. Test deployed agent
cd ../../backend/my-agent
uv run test_full.py  # Test against real AWS

# 6. Check logs if issues
aws logs tail /aws/lambda/myapp-my-agent --follow
```

### Project Structure You'll Create

```
my-ai-app/
├── CLAUDE.md                    ← Copy of TEMPLATE_ALEX_KB.md
├── .env                         ← AWS credentials and ARNs
├── .gitignore
├── README.md
│
├── backend/
│   ├── orchestrator/            ← Main coordinator agent
│   │   ├── agent.py
│   │   ├── lambda_handler.py
│   │   ├── templates.py
│   │   ├── test_simple.py
│   │   ├── test_full.py
│   │   └── package_docker.py
│   │
│   ├── specialist_1/            ← Your specialist agents
│   ├── specialist_2/
│   ├── specialist_N/
│   │
│   ├── database/                ← Shared database library
│   │   ├── db.py
│   │   ├── schema.sql
│   │   └── init_db.py
│   │
│   └── api/                     ← FastAPI backend (optional)
│
├── terraform/
│   ├── 1_permissions/           ← IAM setup
│   ├── 2_core_infra/            ← Aurora + SQS
│   └── 3_agents/                ← Lambda agents
│
├── frontend/                    ← Next.js or Vite (optional)
│   ├── pages/
│   ├── components/
│   └── lib/
│
└── scripts/
    ├── kb_start.py              ← Development server
    └── AWS_START_STOP/          ← Cost management utilities
```

---

## 🐛 Troubleshooting

### Common Issues

**"AccessDenied" errors**
→ Check IAM permissions in AWS Console
→ Ensure Bedrock model access is granted
→ Verify ARNs in `.env` are correct

**"Docker not found" during packaging**
→ Start Docker Desktop
→ Wait for it to fully initialize
→ Retry `uv run package_docker.py`

**"Secret not found" after recreating database**
→ Aurora secret ARN has random suffix that changes
→ Run `terraform output` in `2_core_infra`
→ Update `.env` with new `AURORA_SECRET_ARN`

**Agent tests fail locally**
→ Check `.env` has correct values
→ Test AWS credentials: `aws sts get-caller-identity`
→ Verify Bedrock model access in region

**Frontend won't start**
→ Check `npm install` completed successfully
→ Verify ports aren't already in use (3000, 5173)
→ Check `.env.local` has correct API URLs

### Debug Commands

```bash
# Check AWS credentials
aws sts get-caller-identity

# Check Lambda logs
aws logs tail /aws/lambda/myapp-agent --follow

# Check database status
aws rds describe-db-clusters --db-cluster-identifier myapp-cluster

# Test Lambda directly
aws lambda invoke \
  --function-name myapp-agent \
  --payload '{"test": "data"}' \
  response.json

# Check SQS queue
aws sqs get-queue-attributes \
  --queue-url $(grep SQS_QUEUE_URL .env | cut -d= -f2) \
  --attribute-names All
```

---

## 🤝 Getting Help

### With Claude Code

```bash
# Start Claude Code in your project
claude-code

# Claude will automatically read CLAUDE.md
# Ask questions like:
"How do I add a new specialist agent?"
"Show me the database access pattern"
"Help me deploy my agents to Lambda"
"What's the cost of running this?"
```

### Documentation

1. **QUICK_START.md** - Fastest path to working system
2. **TEMPLATE_IMPLEMENTATION_GUIDE.md** - Complete implementation guide
3. **TEMPLATE_ALEX_KB.md** - Full pattern reference
4. **Alex `/guides`** - Deep-dive learning resources

### Contact

For issues with the Alex project itself:
- Instructor: Ed Donner (ed@edwarddonner.com)
- Course: "AI in Production" on Udemy
- GitHub: [Alex Project Repository]

---

## 📋 Quick Decision Matrix

**Choose your approach:**

| If you want to... | Use... | Time |
|-------------------|--------|------|
| See it work ASAP | QUICK_START.md | 30 min |
| Build production app | TEMPLATE_IMPLEMENTATION_GUIDE.md | 2-4 hours |
| Learn AWS deeply | Alex course guides 1-8 | 16-20 hours |
| Understand patterns | TEMPLATE_ALEX_KB.md | Reference |
| Get AI help | Copy as CLAUDE.md, use Claude Code | Ongoing |

---

## 🎯 Success Criteria

After following the guides, you should have:

✅ Multi-agent system deployed on AWS
✅ Lambda functions running agents with OpenAI Agents SDK
✅ Aurora database with your schema
✅ SQS queue for orchestration
✅ Local testing with mocks
✅ Deployment testing against real AWS
✅ (Optional) Frontend connected to agents
✅ (Optional) Vector search with S3 Vectors

---

## 🚦 Next Steps After Setup

Once your basic system is running:

1. **Add More Agents** - Copy specialist agent template
2. **Implement Tools** - Add external API integrations
3. **Add RAG** - Deploy SageMaker embeddings + S3 Vectors
4. **Add Authentication** - Clerk or Cognito integration
5. **Add Monitoring** - CloudWatch dashboards + alarms
6. **Add CI/CD** - GitHub Actions (see Alex `.github/workflows`)
7. **Optimize Costs** - Use minimize_costs.py utility
8. **Scale Up** - Adjust Lambda memory/timeout, Aurora capacity

---

## 📊 Feature Comparison

| Feature | Quick Start | Full Implementation | Alex Course |
|---------|-------------|---------------------|-------------|
| Working agent | ✅ | ✅ | ✅ |
| Database | ✅ | ✅ | ✅ |
| Multiple agents | ❌ | ✅ | ✅ |
| Vector search | ❌ | Optional | ✅ |
| Frontend | ❌ | Optional | ✅ |
| Production features | ❌ | ✅ | ✅ |
| Deep learning | ❌ | ❌ | ✅ |
| Time required | 30 min | 2-4 hours | 16-20 hours |

---

**Ready to build?** Start with `QUICK_START.md` to get running in 30 minutes! 🚀
