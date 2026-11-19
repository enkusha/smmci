// Builds the HiLCoE senior project final document for the SMMCI system.
const fs = require("fs");
const path = require("path");
const {
  Document, Packer, Paragraph, TextRun, HeadingLevel, AlignmentType, Table, TableRow, TableCell,
  WidthType, ShadingType, BorderStyle, ImageRun, PageBreak, Footer, PageNumber, TableOfContents,
  LevelFormat, VerticalAlign,
} = require("docx");

const SCRATCH = __dirname;
const FIGS = path.join(SCRATCH, "figs");
const LOGO = path.join(SCRATCH, "images", "hilcoe_logo.png");
const OUT = process.argv[2];

const BODY = "Times New Roman";
const TEXT_W = 9026; // A4 width minus 1" margins, in DXA
const NAVY = "1F3864";

// ------------------------------------------------------------------ inline markup: **bold**, *italic*, `code`
function runs(text, base = {}) {
  const out = [];
  const re = /(\*\*[^*]+\*\*|\*[^*]+\*|`[^`]+`)/g;
  let last = 0, m;
  while ((m = re.exec(text))) {
    if (m.index > last) out.push(new TextRun({ text: text.slice(last, m.index), ...base }));
    const t = m[0];
    if (t.startsWith("**")) out.push(new TextRun({ text: t.slice(2, -2), bold: true, ...base }));
    else if (t.startsWith("`")) out.push(new TextRun({ text: t.slice(1, -1), font: "Courier New", size: (base.size || 24) - 2 }));
    else out.push(new TextRun({ text: t.slice(1, -1), italics: true, ...base }));
    last = m.index + t.length;
  }
  if (last < text.length) out.push(new TextRun({ text: text.slice(last), ...base }));
  return out;
}

const body = [];
const figures = [];
const tables = [];
let listInstance = 0;

const P = (text, opts = {}) => body.push(new Paragraph({
  children: runs(text), alignment: opts.align || AlignmentType.JUSTIFIED,
  spacing: { after: 120 }, ...opts.para,
}));
const H1 = (t) => body.push(new Paragraph({ text: t, heading: HeadingLevel.HEADING_1, pageBreakBefore: true }));
const H2 = (t) => body.push(new Paragraph({ text: t, heading: HeadingLevel.HEADING_2 }));
const H3 = (t) => body.push(new Paragraph({ text: t, heading: HeadingLevel.HEADING_3 }));
const BUL = (items, level = 0) => items.forEach((t) => body.push(new Paragraph({
  children: runs(t), numbering: { reference: "bullets", level }, spacing: { after: 60 }, alignment: AlignmentType.LEFT,
})));
const NUM = (items) => {
  listInstance += 1;
  items.forEach((t) => body.push(new Paragraph({
    children: runs(t), numbering: { reference: "numbers", level: 0, instance: listInstance }, spacing: { after: 60 },
  })));
};
const CODE = (lines) => {
  lines.split("\n").forEach((l) => body.push(new Paragraph({
    children: [new TextRun({ text: l.length ? l : " ", font: "Courier New", size: 17 })],
    shading: { type: ShadingType.CLEAR, color: "auto", fill: "F2F4F7" },
    spacing: { line: 240, before: 0, after: 0 }, indent: { left: 200 },
  })));
  body.push(new Paragraph({ spacing: { before: 0, after: 0, line: 240 }, children: [new TextRun({ text: "", size: 12 })] }));
};

function pngSize(file) {
  const b = fs.readFileSync(file);
  return { w: b.readUInt32BE(16), h: b.readUInt32BE(20), data: b };
}
const FIG = (file, caption, maxWidthIn = 6.2, maxHeightIn = 8.3) => {
  const { w, h, data } = pngSize(path.join(FIGS, file));
  let wid = maxWidthIn * 0.92 * 96, hei = (wid * h) / w;
  if (hei > maxHeightIn * 0.92 * 96) { hei = maxHeightIn * 0.92 * 96; wid = (hei * w) / h; }
  figures.push(caption);
  body.push(new Paragraph({ alignment: AlignmentType.CENTER, keepNext: true, spacing: { before: 120, after: 60 },
    children: [new ImageRun({ type: "png", data, transformation: { width: Math.round(wid), height: Math.round(hei) } })] }));
  body.push(new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 200 },
    children: [new TextRun({ text: `Figure ${figures.length}: ${caption}`, italics: true, size: 20 })] }));
};

const border = { style: BorderStyle.SINGLE, size: 4, color: "8C96A8" };
const borders = { top: border, bottom: border, left: border, right: border };
function cell(text, width, header = false, fill) {
  return new TableCell({
    borders, width: { size: width, type: WidthType.DXA }, verticalAlign: VerticalAlign.TOP,
    shading: header ? { fill: NAVY, type: ShadingType.CLEAR, color: "auto" } : fill ? { fill, type: ShadingType.CLEAR, color: "auto" } : undefined,
    margins: { top: 60, bottom: 60, left: 100, right: 100 },
    children: String(text).split("\n").map((line) => new Paragraph({
      spacing: { line: 240, after: 20 },
      children: runs(line, { size: 20, color: header ? "FFFFFF" : undefined, bold: header || undefined }),
    })),
  });
}
const TABLE = (caption, headers, rows, widths) => {
  const sum = widths.reduce((a, b) => a + b, 0);
  const ws = widths.map((x) => Math.round((x / sum) * TEXT_W));
  ws[ws.length - 1] += TEXT_W - ws.reduce((a, b) => a + b, 0);
  tables.push(caption);
  body.push(new Paragraph({ keepNext: true, spacing: { before: 160, after: 80 },
    children: [new TextRun({ text: `Table ${tables.length}: ${caption}`, italics: true, size: 20, bold: true })] }));
  body.push(new Table({
    width: { size: TEXT_W, type: WidthType.DXA }, columnWidths: ws,
    rows: [new TableRow({ tableHeader: true, children: headers.map((h, i) => cell(h, ws[i], true)) }),
      ...rows.map((r, ri) => new TableRow({ children: r.map((c, i) => cell(c, ws[i], false, ri % 2 ? "F5F7FA" : undefined)) }))],
  }));
  body.push(new Paragraph({ spacing: { before: 0, after: 0, line: 240 }, children: [new TextRun({ text: "", size: 16 })] }));
};

// =================================================================== CHAPTER 1
H1("Chapter 1: Introduction");
H2("1.1 Background");
P("Social media has become one of the main places where people express opinions about organizations, products, public services and public figures. In Ethiopia, YouTube is widely used by media houses, banks, telecom providers, government offices, artists and religious and community channels, and every popular video can attract hundreds or thousands of comments. These comments are a direct, unsolicited signal of public opinion: they reveal satisfaction, complaints, emerging issues and the general mood of an audience long before formal surveys could.");
P("Reading these comments manually does not scale. A communications officer can read a few dozen comments, but not several thousand per week across many videos and channels. In addition, Ethiopian audiences rarely write in one language: comments mix Amharic in the Ge'ez script, English, and Amharic typed with Latin letters (for example *betam des ylal* — \"it is very pleasing\"), together with emojis and informal spelling. Most commercial social-listening tools are built and tuned for high-resource languages such as English and handle Ge'ez script and Romanized Amharic poorly or not at all.");
P("This project, **Social Media Monitoring and Comment Intelligence (SMMCI)**, addresses that gap. It is a web-based system that automatically collects public YouTube comments for an organization's channels, analyses them with pretrained transformer-based language models for Amharic and English, organizes the results by sentiment, aspect and topic, and raises alerts when public opinion turns negative or spam increases.");

H2("1.2 Existing System");
P("Organizations that want to understand their YouTube audience currently rely on one or more of the following approaches:");
BUL([
  "**Manual reading.** Staff open YouTube Studio and read comments one by one. This is slow, inconsistent between people, and impossible to keep up with at scale. Results are rarely recorded in a structured way, so trends over time are lost.",
  "**Platform analytics.** YouTube Studio reports views, likes and comment counts, but it does not tell the organization *what* people feel or *why*. A video with 2,000 comments may be full of praise or full of complaints; the counts look the same.",
  "**International social-listening software.** Commercial tools provide dashboards and sentiment scores, but they are expensive, are mainly optimized for English and other high-resource languages, and generally do not understand Amharic in Ge'ez script or Amharic written in Latin letters.",
  "**General-purpose AI chatbots and translators.** Staff sometimes paste a few comments into a chatbot or a translation service. This works for a handful of comments, but it is manual, has no memory of past results, produces no aggregated statistics, cannot monitor a channel continuously and cannot raise alerts.",
]);
P("The common weakness is that none of these approaches turns a continuous stream of multilingual Ethiopian comments into structured, trackable and actionable information.");

H2("1.3 Statement of the Problem");
P("Ethiopian organizations that communicate through YouTube lack an affordable, automated way to understand what their audience is saying. Specifically:");
NUM([
  "**Volume.** Comment sections grow faster than staff can read them, so important complaints and sudden waves of negative reaction are noticed late or not at all.",
  "**Language.** Audience comments mix Amharic (Ge'ez script), English and Romanized Amharic. Widely used tools misclassify or ignore such text. In our own measurement on a real Ethiopian channel (Chapter 5), a standard language detector labelled Romanized Amharic comments as Danish, Welsh, German, Indonesian and other unrelated languages.",
  "**Granularity.** A single overall sentiment score does not tell an organization which part of its service people are reacting to — price, quality, customer service, an individual presenter, and so on.",
  "**Noise.** Spam, promotional links and emoji-only comments dilute genuine feedback.",
  "**Reaction time.** Without automatic thresholds, there is no early warning when the share of negative comments rises.",
]);
P("The problem addressed by this project is therefore the absence of a system that continuously collects YouTube comments, understands Amharic and English (including Romanized Amharic), measures sentiment overall and per aspect, filters noise, and alerts the organization when attention is needed.");

H2("1.4 Objectives");
H3("1.4.1 General Objective");
P("To design and develop a web-based Social Media Monitoring and Comment Intelligence system that automatically collects public YouTube comments, performs Aspect-Based Sentiment Analysis on Amharic and English content using pretrained deep learning models, and alerts users when audience sentiment or spam crosses configurable thresholds.");
H3("1.4.2 Specific Objectives");
BUL([
  "To study the current practices and tools used to monitor YouTube comments and identify their limitations for Ethiopian, multilingual content.",
  "To collect videos and comments from selected YouTube channels through the official YouTube Data API v3, with resumable, quota-aware ingestion.",
  "To detect the language of each comment, including Amharic in Ge'ez script, English, and Amharic written in Latin letters (Romanized Amharic).",
  "To classify the sentiment of each comment (positive, neutral, negative) by routing Amharic text to an African-language model and English text to a social-media English model.",
  "To associate comments with user-defined aspects (for example price, quality, service) and summarize sentiment per aspect and per source.",
  "To detect simple spam and group comments into discussion topics.",
  "To raise, acknowledge and resolve alerts when negative sentiment, low average sentiment or spam exceed workspace thresholds.",
  "To provide a bilingual (English/Amharic) web dashboard for workspaces, sources, comments, analytics and alerts with role-based access.",
  "To test the system with automated and end-to-end tests and evaluate it on real Ethiopian YouTube comments.",
]);

H2("1.5 Proposed System");
P("The proposed SMMCI system is organized around **workspaces**. A workspace represents one organization or brand. A user creates a workspace, connects the organization's YouTube account, adds YouTube channels or individual video links as **sources**, and defines the **aspects** that matter to the organization. The system then:");
NUM([
  "Collects the latest videos and their comments from each source, on demand or on a schedule.",
  "Cleans each comment and detects its language and whether it is spam.",
  "Classifies its sentiment with the most suitable pretrained model for its language.",
  "Matches it to the workspace's aspects and groups it into topics.",
  "Aggregates the results per source and aspect, evaluates alert thresholds and stores everything in a relational database.",
  "Presents the results in a web dashboard with charts, filters, examples and alerts.",
]);
P("Heavy model inference runs in a separate background worker process so that the web interface stays responsive while thousands of comments are analysed. Each source shows a live progress bar while its comments are collected and analysed.");
P("Accounts are protected by e-mail verification, password reset by e-mail and password change, and changing a password signs the account out on other devices. A **platform administrator** manages user accounts and watches system health from a separate admin dashboard, without access to the comments or analysis inside workspaces.");

H2("1.6 What Makes the System Unique");
P("SMMCI is sometimes compared with general AI chatbots or online translators, because all of them \"understand text\". The difference is in purpose and design. A chatbot answers a question about the text you paste into it; SMMCI is a monitoring system that continuously watches channels, measures opinion consistently, remembers results over time and acts on them. Table " + (tables.length + 1) + " summarizes the differences.");
TABLE("SMMCI compared with general AI chatbots, translators and generic sentiment tools",
  ["Aspect", "General AI chatbot", "Online translator", "Generic sentiment tool", "SMMCI (this project)"],
  [
    ["Input", "Text pasted manually by a user", "Text pasted manually", "Usually English text uploads", "Automatic collection from YouTube channels via the official API"],
    ["Scale", "A few comments per request", "A few sentences", "Batch, but language-limited", "Thousands of comments per run, processed in a background worker"],
    ["Ethiopian languages", "Variable; inconsistent on Ge'ez and Romanized Amharic", "Translates, does not measure opinion", "Typically English-only", "Routes Ge'ez and Romanized Amharic to an AfriSenti-trained model; English to a Twitter-trained model"],
    ["Consistency", "Answers can differ each time for the same text", "Not applicable", "Consistent", "Same model and settings give the same label every run; results are stored"],
    ["Memory / trends", "None between sessions", "None", "Limited", "Every comment, label and score is stored; trends over days and sources"],
    ["Aspect & topic view", "Only if asked in each prompt", "No", "Rarely", "Per-aspect scores and topic clusters for every workspace"],
    ["Alerts", "No", "No", "Rarely", "Threshold alerts for negative %, low average score and spam %"],
    ["Privacy", "Comments sent to an external service", "Sent to external service", "Varies", "Models run locally; commenter identities are anonymized in the UI"],
    ["Cost", "Per-use subscription", "Free / per-use", "Subscription", "Open-source components; free YouTube API quota"],
  ], [1.2, 1.6, 1.3, 1.4, 2.2]);
P("In short, SMMCI combines **automatic data collection**, **language-aware model routing for Ethiopian text**, **structured storage**, **aspect and topic aggregation** and **alerting** into one system. Its distinguishing contribution in this project is explicit handling of Romanized Amharic, which standard tools misidentify (Section 5.5).");

H2("1.7 Scope and Limitations");
H3("1.7.1 Scope");
BUL([
  "**Platform:** YouTube public videos and comments, collected through the YouTube Data API v3 with the system's API key. Users may also connect their own YouTube account through Google OAuth (read-only); this step is optional and can be skipped.",
  "**Languages:** Amharic (Ge'ez script), Romanized Amharic, and English. Other languages are detected and analysed with the English path as a fallback.",
  "**Sources:** whole YouTube channels, or single videos added by their link (watch, youtu.be, Shorts or live links).",
  "**Analysis:** language detection, spam heuristics, sentiment classification, keyword-based aspect matching, TF-IDF/K-means topic clustering, aggregation, threshold alerts, built-in narrative summaries and live progress tracking.",
  "**Users:** organizations represented by workspaces with owner, editor and viewer roles, and a platform administrator who manages accounts.",
  "**Accounts:** registration with a password strength policy and acceptance of the Terms of Service and Privacy Policy, e-mail verification, password reset by e-mail, password change and administrator account management.",
  "**Interface:** a responsive web dashboard in English and Amharic with a light and a dark theme, published online together with a public Privacy Policy and Terms of Service.",
]);
H3("1.7.2 Out of Scope");
BUL([
  "Training new deep learning models from scratch. The system uses pretrained models; the Amharic model was **fine-tuned** on the team's own labelled comments (Section 5.8), and models for further languages are future work (Chapter 7).",
  "Platforms other than YouTube (Facebook, Instagram, TikTok, Telegram, X).",
  "Image, video and audio understanding in the production pipeline. Experimental image modules (OCR, object detection) were started but are not part of the evaluated system.",
  "Toxicity and hate-speech classification, translation of comments, and posting or replying on social media.",
]);
H3("1.7.3 Limitations");
BUL([
  "Sentiment accuracy depends on the models. After fine-tuning, Romanized Amharic is handled much better than before, but it was evaluated on only 25 test comments, so its accuracy is uncertain.",
  "Aspects are found with a keyword list in English, Amharic and Romanized Amharic. When a comment has several clauses, each aspect is scored on its own clause, but aspects that are only implied (not named) are not detected.",
  "Accuracy was measured on 1,500 comments labelled by the team (Sections 5.7 and 5.8). After the improvements it is 83.4% overall on unseen test comments, but Romanized Amharic was represented by only 25 test comments.",
  "The free YouTube API quota (10,000 units per day) limits how many channels can be collected daily (single video links cost only about 2 units).",
  "Tigrinya, which is also written in Ge'ez script, is currently treated as Amharic, and comments made only of emoji are labelled neutral.",
  "The online deployment (Section 4.5) uses free cloud plans: the API and the database pause when they are not used, so the first request after a pause can take up to about a minute, and the analysis worker runs on a team computer because the free servers do not have enough memory for the model.",
  "The first analysis run downloads about 3 GB of model weights and requires a computer with at least 8 GB of RAM.",
]);

H2("1.8 Methodology");
P("The project follows an **iterative, object-oriented software engineering** approach (OOSE), as advocated by the HiLCoE senior project guideline. Each iteration delivered a working slice of the system that was tested before the next iteration began.");
H3("1.8.1 Requirements Gathering");
BUL([
  "**Document and system review:** study of YouTube Studio analytics, YouTube Data API documentation and publicly described social-listening tools.",
  "**Observation of real data:** collection and manual inspection of real comments from an Ethiopian YouTube channel to understand language mixing, emoji use and spam patterns.",
  "**Informal discussions** with potential users (communication and media staff) about what they need to see.",
]);
H3("1.8.2 Analysis and Design");
P("Requirements are modelled with UML: use case diagrams and descriptions, activity diagrams, an analysis class model, sequence diagrams and state charts. The design is documented as a System Design (architecture, subsystems, deployment, data and access control) and an Object Design (packages, classes and interfaces).");
H3("1.8.3 Implementation");
P("The backend is implemented in Python with FastAPI and PostgreSQL; the frontend in TypeScript with Next.js and Tailwind CSS. Natural language processing uses the Hugging Face Transformers library with pretrained models. Source code is organized into modular packages (routes, services, ingestion, analysis pipeline, workers).");
H3("1.8.4 Testing and Evaluation");
P("Unit tests (pytest) validate individual functions; integration tests validate the ingestion pipelines with mocked external services; API contract tests validate endpoints; and end-to-end tests are executed manually against the running system with real YouTube data. The analysis pipeline is evaluated on real Ethiopian YouTube comments: 71 comments from a gospel music channel, comparing results before and after the team's improvements, and 368 comments from two news and interview videos. Finally, 4,857 comments were collected from nine sources, and 1,500 of them were labelled by the three team members to measure the accuracy of the system against human judgement (Section 5.7).");
TABLE("Tools used in each phase",
  ["Phase", "Methods and tools"],
  [
    ["Requirements", "Document review, observation of real comment data, informal interviews"],
    ["Analysis & design", "UML (use case, activity, class, sequence, state chart, deployment), ER modelling; diagrams drawn with Python/Matplotlib"],
    ["Implementation", "Python 3.12, FastAPI, asyncpg, PostgreSQL 17, Hugging Face Transformers, PyTorch, scikit-learn, Next.js 16, React 19, Tailwind CSS 4, VS Code"],
    ["Testing", "pytest, unittest, curl, pgAdmin 4, web browser"],
    ["Evaluation", "Labelling sheets in Microsoft Excel with a written guideline; scikit-learn for accuracy, F1 and Cohen's and Fleiss' kappa"],
    ["Documentation", "Microsoft Word, Matplotlib"],
  ], [1.5, 5]);

H3("1.8.5 Use of AI Assistance");
P("AI assistants (Claude and other chatbots) were used throughout the project as assistance: to review and improve code, to help find and fix defects, to suggest wording for this document and to suggest labels for part of the evaluation comments. All AI output was reviewed, tested and corrected by the team, and the team is responsible for the final system, data and document.");
H2("1.9 Significance and Beneficiaries");
P("The system turns an unmanageable stream of multilingual comments into measurable, trackable information. It saves staff time, provides early warning of negative trends, shows which aspects of a service people react to, and handles Ethiopian language patterns that common tools miss. The main beneficiaries are:");
BUL([
  "**Media organizations** (television stations, news channels) — audience reaction to programmes and presenters.",
  "**Banks, telecoms and service companies** — customer satisfaction and complaints about price, service and applications.",
  "**Government and public institutions** — public reaction to announcements and services.",
  "**Artists, creators and community channels** — understanding and responding to their audience.",
  "**Researchers and students** in Amharic natural language processing — a working platform for collecting and analysing real Ethiopian comment data.",
]);

H2("1.10 Feasibility Analysis");
H3("1.10.1 Technical Feasibility");
P("All components are mature and openly available: FastAPI, PostgreSQL, Next.js and the Hugging Face model hub. The pretrained models used (Twitter-RoBERTa and AfroXLMR-AfriSenti) run on an ordinary laptop CPU. The team has demonstrated the complete pipeline running on a MacBook (Chapter 5), which establishes technical feasibility, and the same components now run online on managed cloud services (Section 4.5).");
H3("1.10.2 Operational Feasibility");
P("The system is a web application that requires no installation for end users, offers an Amharic interface, and follows a simple workflow (connect account → add channel → run → view results). It only reads public data and does not post on users' behalf, which keeps operational risk low.");
H3("1.10.3 Economic Feasibility");
P("Development used free and open-source software, free pretrained models and the free daily YouTube API quota. The only cost is computing hardware the team already owns and internet access for downloading models. Narrative summaries are written by the system itself, so no paid AI service is needed, and e-mail is sent through an ordinary Gmail account. The online deployment uses the free plans of Vercel, Render, Neon and Brevo, so hosting currently costs nothing; always-on operation would need only paid basic plans or one cloud virtual machine.");
H3("1.10.4 Schedule Feasibility");
P("The project runs from the orientation on 10 July 2026 to final document submission on 5 December 2026, as set by the senior project kickoff notice. Re-using pretrained models and fine-tuning only the Amharic model on a small labelled set keeps the implementation within this period. The schedule is shown in Section 1.12.");

H2("1.11 Task Breakdown");
TABLE("Task breakdown and expected outcomes",
  ["Phase", "Key tasks", "Outcome"],
  [
    ["1. Initiation (10–25 Jul 2026)", "Orientation, team formation, title submission (18 Jul), proposal writing and submission (25 Jul)", "Approved title and proposal"],
    ["2. Requirements (26 Jul – 22 Aug)", "Stakeholder and context analysis, review of tools and YouTube API, functional and non-functional requirements", "Requirements specification (Chapter 3)"],
    ["3. Design (18 Aug – 5 Sep)", "Architecture, subsystem decomposition, database and API design, access control", "Design specification (Chapter 4)"],
    ["4. Implementation (25 Aug – 14 Nov)", "Environment set-up, YouTube ingestion, NLP pipeline integration, worker, alerts, dashboard, Amharic improvements, account security, administration, video links and progress tracking", "Working system (Chapter 5)"],
    ["5. Testing (1 Sep – 21 Nov)", "Unit, integration, API and end-to-end tests; evaluation on real comments; usability session", "Test report (Chapter 6)"],
    ["6. Finalization (10 Nov – 5 Dec)", "Final report, user manual, demo and defense preparation", "Final document (hard and soft copy) and demo"],
  ], [1.6, 3.6, 2]);

H2("1.12 Project Schedule");
FIG("gantt.png", "Project schedule (Gantt chart), July – December 2026", 6.3);
TABLE("Work breakdown structure",
  ["ID", "Task", "Start", "Finish", "Days"],
  [
    ["1.1", "Orientation, team formation and title submission", "10 Jul 2026", "18 Jul 2026", "8"],
    ["1.2", "Proposal writing and submission", "18 Jul 2026", "25 Jul 2026", "7"],
    ["2.1", "Stakeholder and context analysis", "26 Jul 2026", "8 Aug 2026", "13"],
    ["2.2", "Requirements specification", "4 Aug 2026", "22 Aug 2026", "18"],
    ["3.1", "Architecture and data design", "18 Aug 2026", "5 Sep 2026", "18"],
    ["4.1", "Environment set-up and YouTube ingestion", "25 Aug 2026", "19 Sep 2026", "25"],
    ["4.2", "NLP pipeline integration (pretrained models)", "10 Sep 2026", "17 Oct 2026", "37"],
    ["4.3", "Analysis worker, alerts and dashboard", "20 Sep 2026", "31 Oct 2026", "41"],
    ["4.4", "Amharic and Romanized Amharic improvements", "20 Oct 2026", "7 Nov 2026", "18"],
    ["4.5", "Accounts, administration, video links and progress tracking", "1 Nov 2026", "14 Nov 2026", "13"],
    ["5.1", "Unit and integration testing (continuous)", "1 Sep 2026", "14 Nov 2026", "74"],
    ["5.2", "End-to-end and usability testing", "5 Nov 2026", "21 Nov 2026", "16"],
    ["6.1", "Final report and user manual", "10 Nov 2026", "5 Dec 2026", "25"],
    ["6.2", "Demo and defense preparation", "28 Nov 2026", "12 Dec 2026", "14"],
  ], [0.6, 3.6, 1.2, 1.2, 0.6]);

// =================================================================== CHAPTER 2
H1("Chapter 2: Literature Review");
H2("2.1 Introduction");
P("This chapter reviews the techniques on which the system is built: sentiment analysis, transformer language models, social-media and African-language sentiment models, aspect-based sentiment analysis, topic discovery and language identification. It ends with the research gap that motivates the project.");

H2("2.2 Sentiment Analysis");
P("Sentiment analysis, also called opinion mining, is the computational study of opinions, sentiments and emotions expressed in text [1]. Approaches fall into three families:");
BUL([
  "**Lexicon and rule-based methods** assign polarity scores to words and combine them with rules. VADER [2] is a well-known rule-based model tuned for social-media text. Such methods are transparent and fast but depend on a word list that rarely exists for low-resource languages such as Amharic.",
  "**Classical machine learning** (for example Naive Bayes or support vector machines over bag-of-words features) learns from labelled examples but struggles with word order, negation and informal language.",
  "**Deep learning**, and in particular pretrained transformer models, learns contextual representations from large text collections and is then adapted to sentiment classification. These models currently give the strongest results on social-media text.",
]);

H2("2.3 Transformers and Pretrained Language Models");
P("The transformer architecture [3] replaced recurrence with self-attention, allowing a model to relate every word in a sentence to every other word in parallel. BERT [4] showed that a transformer encoder pretrained on large unlabelled corpora with a masked-language objective can be fine-tuned for many tasks with little labelled data. RoBERTa [5] improved BERT's pretraining procedure and is the base of the English sentiment model used in this project. The Hugging Face Transformers library [6] provides a common interface to download and run such pretrained models, which is how the system loads all its language models.");
P("The key consequence for this project is **transfer learning**: a model pretrained and fine-tuned by others on a large dataset can be reused directly. This removes the need for a large labelled dataset and for the long training times that are not available within a senior-project schedule.");

H2("2.4 Sentiment Models for Social-Media Text");
P("Social-media text is short, informal and full of emojis, hashtags and spelling variation. TweetEval [7] unified several Twitter classification benchmarks, including sentiment and irony. Building on it, the TimeLMs project [8] released RoBERTa models continuously pretrained on Twitter data; the model *twitter-roberta-base-sentiment-latest* from this family classifies English text as positive, neutral or negative and is used by our system for English comments.");

H2("2.5 Multilingual and African-Language Models");
P("XLM-R [9] is a multilingual transformer pretrained on text in about one hundred languages, including Amharic. Alabi et al. [10] adapted XLM-R to African languages through multilingual adaptive fine-tuning, producing AfroXLMR. AfriSenti [11] is a sentiment benchmark of tweets in fourteen African languages, including Amharic; an AfroXLMR-large model fine-tuned on AfriSenti is publicly available and is used by our system for Amharic comments.");
P("These models are a large step forward for Amharic, but they were trained mainly on text in Ge'ez script. Ethiopian social-media users frequently type Amharic with Latin letters (for example *betam tiru new* — \"it is very good\") because Latin keyboards are more convenient. Such Romanized Amharic has no standard spelling and is under-represented in training data, so both language identifiers and sentiment models handle it poorly. This project measures that problem on real data and introduces a practical detection step for it (Chapter 5).");

H2("2.6 Aspect-Based Sentiment Analysis");
P("Overall sentiment answers *whether* people are positive or negative; Aspect-Based Sentiment Analysis (ABSA) answers *about what*. The SemEval-2014 ABSA task [12] defined the problem of identifying the aspects mentioned in a review (for example *food* or *service*) and the polarity expressed toward each. Full ABSA requires either labelled aspect data or more advanced models. As a first step suited to the project's time frame, our system uses user-defined aspects with keyword lists in English and Amharic and assigns each matching comment's sentiment to those aspects. Learning true per-aspect polarity is identified as future work.");

H2("2.7 Topic Discovery");
P("To show what people talk about without predefined categories, comments can be clustered. TF-IDF weighting [13] represents each comment by how characteristic its words are, and the k-means algorithm [14] groups similar vectors into a chosen number of clusters. The highest-weighted terms of each cluster serve as a human-readable topic label. The method is fast, needs no training data and works for any script, which makes it suitable for mixed Amharic and English comments.");

H2("2.8 Language Identification");
P("Routing each comment to the right model requires knowing its language. Statistical character n-gram identifiers such as *langdetect* [15] work well on longer, standard text but perform poorly on short comments and have no profile for Romanized Amharic. For Ge'ez script, a simple and reliable test is the share of characters in the Ethiopic Unicode block. The system combines a script test, a Romanized Amharic word test developed in this project, and a statistical fallback.");

H2("2.9 Summary of Approaches and Research Gap");
TABLE("Comparison of approaches relevant to Ethiopian YouTube comment analysis",
  ["Approach", "Strengths", "Weaknesses for this problem"],
  [
    ["Lexicon / rule-based (e.g. VADER)", "Transparent, fast, no training", "No reliable Amharic lexicon; misses context and sarcasm"],
    ["Classical ML on bag-of-words", "Simple, cheap to run", "Needs labelled data per language; weak on informal text"],
    ["English transformer (Twitter-RoBERTa)", "Strong on informal English", "Does not understand Amharic or Romanized Amharic"],
    ["African-language transformer (AfroXLMR-AfriSenti)", "Trained on Amharic tweets", "Mostly Ge'ez script; weaker on Romanized Amharic"],
    ["General AI chatbot", "Flexible, conversational", "Manual, inconsistent, no monitoring, storage or alerts"],
    ["This project (SMMCI)", "Automatic collection, language routing, aspects, topics, alerts", "Pretrained models; the Amharic model fine-tuned on 1,029 own labelled comments"],
  ], [2.2, 2.2, 2.6]);
P("The literature provides strong pretrained building blocks, but there is a gap between those models and a usable, continuous monitoring tool for Ethiopian organizations. Existing tools either do not understand Amharic or are not designed for monitoring. In particular, Romanized Amharic — common in real Ethiopian comments — is largely unaddressed. This project fills the gap by integrating suitable pretrained models into a complete monitoring workflow and by explicitly detecting Romanized Amharic so it reaches the Amharic model.");

// =================================================================== CHAPTER 3
H1("Chapter 3: Requirements Analysis and Specification");
H2("3.1 Introduction");
P("This chapter documents the requirements of the SMMCI system: the functions it provides, its users, functional and non-functional requirements, and the analysis models (use cases, activity, class, sequence and state models). It builds on the problem and objectives in Chapter 1.");

H2("3.2 Overview of the Existing System");
P("As described in Section 1.2, YouTube comments are currently monitored manually, through platform analytics that report counts but not opinions, through English-centred commercial tools, or by pasting individual comments into general AI chatbots. Their main drawbacks are: no automation, no Amharic or Romanized Amharic support, no aspect view, no historical storage and no alerts.");

H2("3.3 Proposed System: Function Definition");
TABLE("Main functions of the proposed system",
  ["Function", "Input", "Process", "Output"],
  [
    ["Account & access", "Email, password; Google consent", "Register, verify e-mail, log in with bcrypt-verified password, reset or change password; read-only YouTube OAuth", "Session; verified account; connected YouTube channel"],
    ["Workspace management", "Name, description, brand aliases, aspects, members", "Create workspace; assign owner/editor/viewer roles", "Isolated workspace"],
    ["Source management", "YouTube channel URL or single video link, limits", "Detect link type; resolve channel or video ID; store limits and schedule", "Active source"],
    ["Ingestion", "Source", "Fetch the channel's videos (or the one linked video) and comment threads page by page; deduplicate; resume on failure", "Stored posts and comments"],
    ["Comment analysis", "Pending comments", "Clean, detect language, spam, sentiment, aspects, topics", "Labels, scores, topics per comment"],
    ["Aggregation & alerts", "Analysed comments, thresholds", "Per-source and per-aspect rollups; threshold evaluation", "Summaries; alerts"],
    ["Visualization", "User request", "Query aggregates and comments", "Dashboard, comment list, analytics, alerts"],
    ["Progress tracking", "Source run state, comment counts", "Report stage (queued, collecting, analysing, done, failed) and analysed percentage", "Progress bar per source; header indicator"],
    ["Narrative summary", "Source statistics and aspect results", "Built-in rules write a short paragraph (no external AI service)", "Short written summary"],
    ["Platform administration", "Administrator actions", "List and search accounts; verify, deactivate, reactivate, delete, grant or revoke admin; record every action", "Managed accounts; audit log; system overview"],
  ], [1.5, 1.6, 2.5, 1.6]);

H2("3.4 User Characteristics");
TABLE("User roles",
  ["Role", "Description", "Main permissions"],
  [
    ["Workspace owner", "Person who created the workspace, usually a communications or brand manager", "Everything: manage workspace, members, sources, aspects, alert settings; run analysis; view all results; delete workspace"],
    ["Editor", "Team member who operates the system", "Manage sources, aspects and aliases; run ingestion and analysis; acknowledge alerts; view results"],
    ["Viewer", "Manager or stakeholder who only reads results", "View dashboard, comments, analytics and alerts"],
    ["Platform administrator", "System operator for the whole installation (not a workspace role); the first one is set in the server configuration, others are promoted by an administrator", "Manage user accounts, view system health and YouTube quota, view the audit log; cannot read workspace comments or analysis"],
    ["Scheduler (system actor)", "Background job runner", "Starts ingestion for due sources and queues analysis"],
    ["Analysis worker (system actor)", "Background process", "Analyses comments, refreshes summaries, raises and resolves alerts"],
  ], [1.4, 2.3, 3.3]);

H2("3.5 Functional Requirements");
TABLE("Functional requirements",
  ["ID", "Requirement"],
  [
    ["FR-01", "The system should allow a user to register with full name, email and a password that satisfies the password policy (FR-33)."],
    ["FR-02", "The system should allow registered users to log in and log out, and keep them signed in with a secure session cookie."],
    ["FR-03", "The system should allow a user to connect a YouTube account through Google OAuth with read-only permission, or to skip this step and connect later in Settings."],
    ["FR-04", "The system should allow a user to create, rename and delete workspaces and invite members with owner, editor or viewer roles."],
    ["FR-05", "The system should allow an editor to add a YouTube channel by URL (channel ID, @handle, /c/ or /user/ formats) or a single video by its link (watch?v=, youtu.be, /shorts/, /live/), and resolve it to a channel or video ID."],
    ["FR-06", "The system should allow an editor to set, per source, the maximum videos per run, maximum comments per video and the ingestion interval."],
    ["FR-07", "The system should collect videos and comments (including replies) from each active source on demand and on a schedule."],
    ["FR-08", "The system should not store the same YouTube comment twice and should resume an interrupted collection from where it stopped."],
    ["FR-09", "The system should detect the language of every comment, distinguishing Amharic (Ge'ez), Romanized Amharic and English."],
    ["FR-10", "The system should flag likely spam comments and give each a spam score."],
    ["FR-11", "The system should classify each comment as positive, neutral or negative with a confidence score, using an Amharic model for Amharic text and an English model otherwise."],
    ["FR-12", "The system should allow editors to define aspects and brand aliases, and should score analysed comments against active aspects."],
    ["FR-13", "The system should group comments into topics and show representative keywords."],
    ["FR-14", "The system should let the workspace choose whether only brand-mentioning comments or all comments are analysed."],
    ["FR-15", "The system should allow an editor to run analysis now or clear and re-run analysis for a workspace."],
    ["FR-16", "The system should compute dashboard and analytics aggregates: totals, sentiment breakdown, trends, topics, per-source and per-aspect results."],
    ["FR-17", "The system should list comments with filters and show their language, sentiment, confidence and aspects."],
    ["FR-18", "The system should create alerts when negative share, average score or spam share cross configurable thresholds, and should let users acknowledge and resolve them."],
    ["FR-19", "The system should allow configuration of alert thresholds per workspace."],
    ["FR-20", "The system should generate a short written summary of each source's results (sentiment, aspects, languages, spam) using built-in rules, without an external AI service."],
    ["FR-21", "The system should present its interface in English and Amharic."],
    ["FR-22", "The system should send an e-mail verification link (valid 24 hours, single use) at registration and allow the user to request a new one."],
    ["FR-23", "The system should let a user who forgot the password request a reset link by e-mail (valid 1 hour, single use) and give the same reply whether or not the e-mail has an account."],
    ["FR-24", "The system should let a logged-in user change the password after entering the current one, and should sign the account out on other devices after a password change or reset."],
    ["FR-25", "The system should support a platform administrator role that can only be granted by the server configuration or by another administrator."],
    ["FR-26", "The system should let an administrator search accounts and mark them verified, send a reset link, deactivate or reactivate them, grant or revoke admin rights and delete them; administrators cannot act on their own account and the last administrator cannot be removed."],
    ["FR-27", "The system should record every administrator action in an audit log and show system totals, YouTube quota used today, analysis worker status and recent failures."],
    ["FR-28", "The system should show the live progress of each source run (queued, collecting, analysing with percentage, done or failed) and a summary indicator on every page."],
    ["FR-29", "The system should keep analysing automatically until every collected comment has been analysed by the models."],
    ["FR-30", "The system should give each aspect the sentiment of the part of the comment that mentions it, so that one comment can be positive about one aspect and negative about another."],
    ["FR-31", "The system should keep sessions on the server, end them on logout and after a period without activity, and let the user see and sign out the devices where the account is signed in."],
    ["FR-32", "The system should temporarily block login for an e-mail address after repeated wrong passwords and should reject state-changing requests sent from other websites."],
    ["FR-33", "The system should check every new password (at sign-up, password reset and password change) and accept it only if it has 8 to 64 characters with an uppercase letter, a lowercase letter, a digit and a special character, is not a common or easily guessed password, has no long repetitions or sequences, and does not contain the user's name or e-mail; it should show a strength meter and the rules while the user types."],
    ["FR-34", "The system should require a new user to accept the Terms of Service and Privacy Policy before the account is created, and should record the date and the version accepted."],
    ["FR-35", "The system should publish its Privacy Policy and Terms of Service on public pages that are linked from the home, login and sign-up pages."],
    ["FR-36", "The system should offer a light and a dark theme, follow the device setting until the user chooses, and remember the user's choice."],
  ], [0.8, 6.2]);

H2("3.6 Non-Functional Requirements");
TABLE("Non-functional requirements",
  ["Category", "Requirement"],
  [
    ["Performance", "Dashboard and list pages should respond within a few seconds for workspaces of several thousand comments. Model inference must run in a separate worker process so the web API remains responsive during analysis."],
    ["Reliability", "Ingestion should retry transient failures with exponential back-off, wait for quota reset when the daily YouTube quota is exhausted, and keep a resume cursor. A crashed analysis worker should be restarted automatically. Model loading failures must be logged as errors."],
    ["Security", "Passwords must be stored only as bcrypt hashes and every new password must pass the strength policy (FR-33); sessions use signed, HTTP-only cookies; every workspace endpoint must check membership and role; OAuth uses a one-time state token; YouTube access is read-only. Verification and reset tokens are random, single-use and time-limited; a password change or reset invalidates other sessions; deactivated accounts are signed out on their next request; administrator endpoints are checked on the server and every administrator action is audited."],
    ["Privacy", "Only public comments are collected. Commenter identities are shown as anonymous labels in the interface, in line with Ethiopia's Personal Data Protection Proclamation No. 1321/2024 [16]. Administrators see account information only, not workspace content. A public Privacy Policy explains what is collected and why, and the use of Google user data follows the Google API Services User Data Policy [23]."],
    ["Usability", "The interface should be readable (sufficient text contrast), responsive on laptop and mobile screens, render Ge'ez script correctly and offer an Amharic language option. Long-running work must show visible progress. Light and dark themes must both keep sufficient contrast."],
    ["Maintainability", "Code is organized into modular packages with automated unit and integration tests; configuration is read from environment variables; the API is self-documented (OpenAPI)."],
    ["Availability", "The web application and the API are hosted on cloud services with automatic HTTPS and are redeployed automatically from the code repository. On the free plans used, services pause when idle and resume on the next request; the web application must wait for this instead of failing."],
    ["Portability", "The system runs on macOS, Linux and Windows with Python 3.12, Node.js 20+ and PostgreSQL 14+; the same code runs on managed cloud services (Section 4.5) or on a single Linux server behind HTTPS."],
  ], [1.4, 5.6]);

H2("3.7 System Models");
H3("3.7.1 Scenarios");
P("**Scenario 1 – Monitoring a channel.** Hiwot, the communications officer of a music label, signs up, connects the label's YouTube account and creates a workspace. She adds the label's channel as a source and clicks *Run now*. Within minutes, 71 comments are collected and analysed. On the dashboard she sees that most comments are positive, reads the most confident positive and negative examples, and notices that 17 comments are in Romanized Amharic.");
P("**Scenario 2 – Responding to an alert.** After a controversial announcement, the share of negative comments on a bank's channel rises above 40%. The worker creates an alert. The bank's manager, a viewer, sees the alert badge, opens the Alerts page, reads the related comments and informs the customer-service team. When sentiment recovers, the alert is resolved automatically.");
P("**Scenario 3 – Account recovery and administration.** Dawit, an editor, forgets the account password. Dawit clicks *Forgot password?* on the login page, receives a reset link by e-mail and chooses a new password; older sessions on other devices are signed out. Later Dawit leaves the organization. The platform administrator finds Dawit's account in the admin dashboard and deactivates it; the account is signed out immediately, and the action is recorded in the audit log.");
H3("3.7.2 Use Case Model");
FIG("usecase.png", "Use case diagram of the SMMCI system", 6.2);
const UC = (id, name, actors, pre, flow, post, alt) => TABLE(`Use case description – ${id} ${name}`,
  ["Item", "Description"],
  [["Use case", `${id} ${name}`], ["Actors", actors], ["Preconditions", pre], ["Main flow", flow], ["Postconditions", post], ["Alternative flows", alt]],
  [1.4, 5.6]);
UC("UC1", "Register / log in", "Any user",
  "The system is online.",
  "1. User opens the sign-up page and enters name, email and password.\n2. System validates the password rules and creates the account.\n3. System starts a session and opens the application.\n4. On later visits the user logs in with email and password.",
  "User is authenticated.",
  "Weak password → error message (HTTP 422). Wrong credentials → \"Invalid email or password\" (HTTP 401).");
UC("UC2", "Connect YouTube account", "Owner / editor",
  "User is logged in; Google account owns a YouTube channel.",
  "1. User clicks Connect YouTube.\n2. System redirects to Google with a one-time state token.\n3. User grants read-only access.\n4. System verifies the state, exchanges the code for tokens and stores the channel.",
  "YouTube account is linked to the user.",
  "Access denied, invalid state or no YouTube channel → user is returned to Settings with an error message.");
UC("UC4", "Add and configure source", "Owner / editor",
  "A workspace exists.",
  "1. User opens Sources and clicks Add source.\n2. User pastes a channel URL or a single video link and the polling interval.\n3. System detects the link type and resolves it to a channel or video ID in the background; a video link starts collecting immediately.\n4. User optionally edits limits (videos per run, comments per video).",
  "Source is active and ready to ingest.",
  "Unresolvable URL, private or deleted video → source status becomes error with a reason. Same video added twice → \"This video is already a source\".");
UC("UC5", "Run ingestion", "Owner / editor; Scheduler",
  "Source is active.",
  "1. User clicks Run now (or the scheduler finds the source due).\n2. System fetches recent videos, then comment threads page by page.\n3. System stores new comments and skips duplicates.\n4. System queues an analysis run.",
  "Comments are stored; analysis is queued.",
  "Quota exhausted → retry after quota reset. Comments disabled on a video → video skipped.");
UC("UC6", "Run / reset analysis", "Owner / editor; Analysis worker",
  "Comments exist in the workspace.",
  "1. User triggers analysis (or it is queued after ingestion).\n2. Worker claims the run and processes comments in batches: language, spam, sentiment, aspects, topics.\n3. Worker updates comments, aspect scores and summaries and evaluates alert rules.",
  "Comments are analysed; aggregates and alerts are up to date.",
  "Model fails to load → error logged; run marked failed after retries.");
UC("UC11", "Review alerts", "Owner / editor / viewer",
  "Alert rules exist; analysis has run.",
  "1. User opens Alerts.\n2. System lists new, acknowledged and resolved alerts.\n3. Editor acknowledges or resolves an alert.",
  "Alert status updated.",
  "No alerts → \"No active risks detected\" message.");
UC("UC13", "Verify e-mail / reset password", "Any user",
  "The user has an account; e-mail delivery is configured.",
  "1. After sign-up the system e-mails a verification link (24 h); opening it marks the e-mail verified.\n2. A user who forgot the password clicks Forgot password? and enters the e-mail.\n3. System e-mails a one-time reset link (1 h) and shows the same reply whether or not the account exists.\n4. User opens the link and chooses a new password that meets the rules.",
  "E-mail verified, or password replaced and other sessions signed out.",
  "Expired or reused link → error with a link to request a new one. Logged-in users can also change the password on the Profile page.");
UC("UC14", "Administer accounts and system health", "Platform administrator",
  "User is logged in and is a platform administrator.",
  "1. Administrator opens Admin.\n2. System shows totals, YouTube quota used today, worker status and recent failures.\n3. Administrator searches accounts and chooses an action (verify, send reset link, deactivate, reactivate, grant or revoke admin, delete).\n4. System checks the safety rules, applies the action and records it in the audit log.",
  "Account updated; audit log entry created.",
  "Action on own account, removing the last administrator, or deleting an administrator → refused with an explanation. Non-administrators receive HTTP 403.");
H3("3.7.3 Activity Model");
FIG("activity.png", "Activity diagram from login to insight", 4.6);
H3("3.7.4 Object (Analysis Class) Model");
TABLE("Main analysis classes",
  ["Class", "Responsibility", "Key attributes"],
  [
    ["User", "A person using the system", "id, email, display name, verified, active and admin flags"],
    ["SocialAccount", "A connected YouTube channel and its OAuth tokens", "platform user id, username, tokens, expiry"],
    ["Workspace", "An organization or brand being monitored", "name, owner, primary social account"],
    ["WorkspaceMember", "A user's role in a workspace", "role (owner / editor / viewer)"],
    ["Source", "A YouTube channel or single video collected for a workspace", "type, channel or video id, status, run state, limits, next ingest time"],
    ["Post", "A YouTube video", "video id, title, thumbnail, statistics"],
    ["Comment", "A YouTube comment or reply", "text, language, spam score, sentiment label/score/confidence, topics"],
    ["Aspect", "A dimension the organization cares about", "name, active flag"],
    ["AspectScore", "Sentiment of a comment toward an aspect", "label, score, confidence"],
    ["AspectSummary", "Per-source rollup for an aspect", "positive / neutral / negative counts"],
    ["Alert", "A threshold breach to review", "type, severity, status"],
    ["AnalysisRun", "A queued or running analysis job", "status, processed count"],
    ["AdminAuditEntry", "A recorded administrator action", "administrator, action, target account, time"],
  ], [1.6, 3, 2.4]);
H3("3.7.5 Dynamic Models");
P("The following sequence diagrams show the main interactions; the state charts show the life cycles of alerts, comments and sources. The source state chart includes the run stages that drive the progress bar.");
FIG("seq_login.png", "Sequence diagram – login and YouTube connection", 6.2);
FIG("seq_reset.png", "Sequence diagram – password reset by e-mail", 6.2);
FIG("seq_ingest.png", "Sequence diagram – source ingestion", 6.2);
FIG("seq_analysis.png", "Sequence diagram – analysis and alert generation", 6.2);
FIG("state_alert.png", "State chart – alert life cycle", 5.6);
FIG("state_comment.png", "State chart – comment processing life cycle", 5.6);
FIG("state_source.png", "State chart – source life cycle", 5.6);

H2("3.8 User Interface");
P("The interface is a single-page web dashboard with a sidebar. A first-time user is guided through three steps — sign up, connect YouTube (optional, with a *Skip for now* button), create the first workspace — before reaching the dashboard. A sun/moon button in the header switches between the light and the dark theme. Figure " + (figures.length + 1) + " shows the navigation paths and Table " + (tables.length + 1) + " lists the screens.");
FIG("navigation.png", "User interface navigation map", 6.2);
TABLE("Screens of the user interface",
  ["Screen", "Purpose"],
  [
    ["Login / Sign up", "Account creation and authentication; password strength meter with the rules; required agreement to the Terms of Service and Privacy Policy; English/Amharic and light/dark switches; Forgot password? link"],
    ["Privacy Policy / Terms of Service", "Public pages describing the data collected, its use, cookies, retention and users' rights, and the terms of use"],
    ["Forgot / Reset password", "Request a reset link by e-mail and choose a new password"],
    ["Verify e-mail", "Result of opening the verification link"],
    ["Connect YouTube", "First-run step that links the organization's YouTube account"],
    ["Create workspace", "Name, brand channel, brand aliases and initial aspects"],
    ["Dashboard", "Totals, sentiment mix, active sources, alerts, 7-day volume, most confident positive and negative comments"],
    ["Sources", "Add channels or video links, view status, live progress bar (collect → analyse → done), Run now, edit limits, remove"],
    ["Comment Intelligence", "Filterable list of comments with language, sentiment, confidence, aspects and topics"],
    ["Analytics", "Trends, sentiment breakdown, per-source and per-aspect results, topics, built-in written summary"],
    ["Alerts", "List, acknowledge and resolve alerts"],
    ["Settings", "Connected account, brand aliases, aspects, alert thresholds, members"],
    ["Profile", "Account details, e-mail verification status and resend, change password"],
    ["Admin dashboard", "Administrators only: system overview, account management and audit log"],
    ["Analysis monitor", "Queue, reset and observe analysis runs (administrative page)"],
  ], [1.8, 5.2]);

H2("3.9 Constraints and Assumptions");
BUL([
  "The YouTube Data API v3 free quota is 10,000 units per day; listing a channel's videos costs 100 units per call, a single video link about 2 units, and listing comments 1 unit per page of up to 100 comments.",
  "Sending e-mail needs an SMTP account (a Gmail app password in this project). Some networks block port 587, so port 465 (SSL) is used.",
  "Only public comments are available; videos with comments disabled are skipped.",
  "The analysis host needs internet access on first run to download model weights (about 3 GB) and at least 8 GB of RAM.",
  "Users are assumed to own or manage the YouTube account they connect.",
  "Pretrained models remain available on the Hugging Face hub.",
]);

// =================================================================== CHAPTER 4
H1("Chapter 4: System Design");
H2("4.1 Introduction and Design Goals");
P("This chapter translates the requirements into a design. Section 4.2–4.8 form the System Design Document (architecture, subsystems, deployment, data, access control and boundary conditions); Section 4.9 forms the Object Design Document (packages, classes and interfaces). The design goals are:");
BUL([
  "**Responsiveness:** heavy model inference must never block the web API.",
  "**Robustness:** external failures (quota, network, model download) must not lose data; work resumes where it stopped.",
  "**Language awareness:** each comment must reach the model best suited to its language and script.",
  "**Security and isolation:** organizations must only see their own workspaces.",
  "**Least privilege:** platform administrators manage accounts and watch system health but cannot read workspace content.",
  "**Visibility:** users must always be able to see whether collection and analysis are running, finished or failed.",
  "**Modifiability:** pipeline stages can be improved or replaced independently (for example, replacing a pretrained model with our own trained model later).",
]);

H2("4.2 Candidate Architectures");
TABLE("Candidate architectures considered",
  ["Architecture", "Advantages", "Disadvantages", "Decision"],
  [
    ["Single synchronous monolith", "Simplest to build", "Model inference blocks web requests; long requests time out", "Rejected"],
    ["Microservices", "Independent scaling and deployment", "High operational complexity for a small team and a single machine", "Rejected"],
    ["Modular monolith with a separate background worker", "One code base and database; heavy work isolated in its own process; simple deployment", "Worker and API share the database, so the schema is a shared contract", "**Selected**"],
  ], [1.8, 1.9, 2.2, 1.1]);

H2("4.3 Proposed Software Architecture");
P("The selected architecture has three layers plus a background worker (Figure " + (figures.length + 1) + "). The **presentation layer** is a Next.js web application that calls the backend through a same-origin `/api` proxy. The **application layer** is a FastAPI service exposing REST endpoints for authentication, workspaces, sources, aspects, analytics, comments and alerts; it also hosts the ingestion pipeline and the scheduler. The **analysis worker** is a separate Python process, started and supervised by the API, that loads the deep learning models once and processes queued analysis runs. The **data layer** is a PostgreSQL database shared by the API and the worker. In production, the web application and the API are reached through an HTTPS reverse proxy (Section 4.5), and verification and reset e-mails are sent through an SMTP service.");
FIG("architecture.png", "High-level architecture of the SMMCI system", 6.3);
FIG("pipeline.png", "Comment analysis pipeline and language routing", 6.3);

H2("4.4 Subsystem Decomposition");
TABLE("Subsystems",
  ["Subsystem", "Responsibility", "Main modules"],
  [
    ["Authentication & accounts", "Registration, login, sessions, e-mail verification, password reset and change, session invalidation, Google OAuth, token refresh", "routes/auth.py, routes/social_accounts.py, services/auth_repository.py, services/email.py, services/google_oauth.py, services/token_refresh.py, middleware/auth.py"],
    ["Platform administration", "Account management, system overview, audit log", "routes/admin.py, services/admin_repository.py"],
    ["Workspace management", "Workspaces, members, roles, brand aliases, aspects, alert settings", "routes/workspaces.py, services/workspace_repository.py, middleware/workspace_access.py"],
    ["Ingestion", "Channel and video link resolution, YouTube API client, quota tracking, normalization, resumable video and comment collection, retries, run-state tracking", "services/source_resolver.py, ingestion/youtube_client.py, post_pipeline.py, comment_pipeline.py, normalizer.py, retry.py, ingestion_repository.py"],
    ["Scheduling", "Periodic ingestion, retries, token refresh, analysis queueing", "scheduler/scheduler.py"],
    ["Analysis", "Language detection, spam, sentiment, aspects, topics, aggregation, alerts", "workers/analysis_worker.py, services/analysis_pipeline/*"],
    ["Analytics & alerts", "Dashboard aggregates, analytics, comment listing, source progress, alert lifecycle", "services/analytics_repository.py, services/alert_repository.py, routes/workspaces.py"],
    ["Narrative summary", "Built-in, rule-based written summary per source", "services/builtin_summary.py"],
    ["Presentation", "Web pages, contexts, API client, translations", "frontend/app, frontend/components, frontend/lib"],
  ], [1.6, 2.4, 3]);

H2("4.5 Hardware/Software Mapping");
P("The system is deployed online at **https://smmci.vercel.app** on managed cloud services (Figure " + (figures.length + 1) + "). Each component runs where it fits best [24], [25]:");
BUL([
  "**Vercel** hosts the Next.js web application on a global content delivery network with automatic HTTPS. Every request to `/api/…` is forwarded to the API, so the browser talks only to the website's own address and the session cookie stays first-party.",
  "**Render** runs the FastAPI application under Uvicorn. At every start it first applies any new database migrations and then serves the API; it collects comments from the YouTube Data API and sends e-mails through the **Brevo** transactional e-mail API over HTTPS [26].",
  "**Neon** provides a managed PostgreSQL 17 database; every connection is encrypted with TLS.",
  "The **analysis worker** loads the fine-tuned model (about 2.2 GB, 3–4 GB of memory when running) and therefore runs on a separate machine — currently a team computer with an Apple M2 Pro processor — that connects to the same Neon database, claims queued analysis runs and writes the results back. A private copy of the model is kept on the **Hugging Face Hub**, so the worker can be moved to another machine by downloading it.",
  "The source code is kept in a private **GitHub** repository; pushing a change to the main branch rebuilds and redeploys the website and the API automatically.",
]);
P("This split is possible because the design already separates the analysis worker from the web API and lets the two communicate only through the database (Section 4.4). Moving the worker to an always-on server with at least 4 GB of memory, or the API and database to paid always-on plans, requires no code changes. Table " + (tables.length + 1) + " compares the online deployment with the development environment.");
FIG("deployment.png", "Deployment diagram of the online system", 6.2);
TABLE("Online deployment and development environment",
  ["Item", "Online deployment", "Development"],
  [
    ["Web application", "Vercel (Next.js, global CDN, automatic HTTPS); https://smmci.vercel.app", "Next.js dev server on port 3000"],
    ["API", "Render web service (Python 3.12.8, Uvicorn; migrations run at start)", "Uvicorn with --reload on port 5000"],
    ["Database", "Neon managed PostgreSQL 17 (AWS us-east-1), TLS connections", "PostgreSQL 17.9 (Postgres.app), pgAdmin 4"],
    ["Analysis worker", "Team computer (Apple M2 Pro, 16 GB, MPS acceleration) connected to Neon", "Same computer, local database"],
    ["Model storage", "Local copy plus a private Hugging Face Hub repository", "Local folder models/afroxlmr-smmci"],
    ["E-mail", "Brevo transactional e-mail API over HTTPS", "Gmail SMTP over SSL (465) or printed to the console"],
    ["Code and releases", "Private GitHub repository; automatic deployment on every push to main", "Local Git repository"],
    ["Configuration", "Environment variables in the Render and Vercel dashboards; ENV=production (secure-only cookies, strong secret required)", ".env file with localhost addresses"],
  ], [1.4, 3.1, 2.5]);

H2("4.6 Persistent Data Management");
P("PostgreSQL stores all persistent data in 28 application tables created by 22 ordered SQL migrations (a 29th table records which migrations have run). Figure " + (figures.length + 1) + " shows the core entities. UUID primary keys are used throughout; a unique index prevents the same YouTube comment from being stored twice; JSON and array columns hold topics and aspect lists.");
FIG("er.png", "Entity–relationship diagram of the core tables (unlabelled links are one-to-many)", 6.3);
TABLE("Main database tables",
  ["Table", "Purpose"],
  [
    ["users, user_passwords", "Accounts (verified, active and admin flags, date and version of the accepted Terms, onboarding choices) and bcrypt password hashes"],
    ["user_sessions, login_attempts", "Server-side sessions (only a SHA-256 hash of each session token, last activity, how it ended) and login attempts for the brute-force lockout"],
    ["email_verification_tokens, password_reset_tokens", "One-time tokens for verification and password reset"],
    ["social_accounts, oauth_states", "Connected YouTube accounts, OAuth tokens and one-time CSRF state"],
    ["workspaces, workspace_members", "Organizations and member roles"],
    ["workspace_brand_aliases, workspace_alert_settings", "Brand names and alert thresholds per workspace"],
    ["sources", "YouTube channels or single videos, status, run state, limits and schedule"],
    ["posts", "Videos with title, thumbnail and statistics"],
    ["analysis_jobs, youtube_comments", "Collection jobs and comments with analysis results"],
    ["aspects, comment_aspect_scores, aspect_summaries", "Aspects, per-comment aspect sentiment and per-source rollups"],
    ["alerts, analysis_worker_runs", "Alerts and the analysis job queue"],
    ["ingestion_cursors, ingestion_job_log", "Resume points and logs for collection"],
    ["absa_summaries, post_sentiment", "Built-in written summaries; experimental thumbnail analysis"],
    ["admin_audit_log", "Every administrator action: who, what, on which account, when"],
  ], [3, 4]);

H2("4.7 Access Control and Security");
TABLE("Access matrix by role",
  ["Operation", "Owner", "Editor", "Viewer"],
  [
    ["View dashboard, comments, analytics, alerts", "Yes", "Yes", "Yes"],
    ["Add / edit / remove sources, run ingestion", "Yes", "Yes", "No"],
    ["Manage aspects and brand aliases", "Yes", "Yes", "No"],
    ["Run or reset analysis", "Yes", "Yes", "No"],
    ["Acknowledge / resolve alerts", "Yes", "Yes", "No"],
    ["Invite / remove members, update workspace", "Yes", "No", "No"],
    ["Delete workspace", "Yes", "No", "No"],
  ], [3.6, 1.1, 1.1, 1.1]);
BUL([
  "**Authentication** uses server-side sessions. The signed, HTTP-only cookie (secure-only in production) carries only a random 256-bit session token; the session itself is stored in the database, and only a SHA-256 hash of the token is kept, so a leaked database does not reveal usable cookies. A session ends on logout, after 120 minutes without activity or after 7 days at most, and a new token is issued at every login (protection against session fixation). Passwords are hashed with bcrypt at cost factor 12, and login responses are timing-safe so attackers cannot discover which emails exist.",
  "**Password policy:** every new password (sign-up, reset, change) is checked on the server against the rules of FR-33, following current guidance that favours length and the rejection of common and personal passwords [22]. The check compares the password, after undoing common letter substitutions such as *P@ssw0rd*, with a list of common and locally popular words, and rejects passwords that contain the user's name or e-mail. The web application shows the same rules and a strength meter while the user types, but only the server check is trusted.",
  "**Terms acceptance:** the server refuses a registration that has not accepted the Terms of Service and Privacy Policy, and stores the date and the version accepted with the account.",
  "**Authorization** is enforced on every workspace endpoint by dependencies that check the caller's membership and role; non-members receive HTTP 403.",
  "**OAuth** requests only read-only YouTube scope and use a one-time state token to prevent cross-site request forgery.",
  "**Privacy:** commenter identities are replaced by anonymous labels in the comment views.",
  "**Input validation:** all request bodies are validated with Pydantic models; invalid input is rejected with HTTP 422.",
  "**E-mail verification and password reset** use random 64-character tokens that are single-use and expire after 24 hours and 1 hour respectively; requesting a new link cancels the old one, and the reset request gives the same reply whether or not the account exists, so it cannot be used to discover accounts. E-mails are sent in the background after the reply, so the response time does not reveal it either.",
  "**Session invalidation:** a password change ends every other session of the account (the device that made the change stays signed in); a password reset and an administrator's deactivation end all sessions. Users can see their signed-in devices on the Profile page and sign out one or all other devices.",
  "**Cross-site request forgery:** every POST, PUT, PATCH and DELETE request that carries an Origin or Referer header from another website is rejected with HTTP 403, in addition to the CORS rules that allow only the application's own address.",
  "**Brute-force protection:** after 5 wrong passwords for the same e-mail within 15 minutes, login is blocked (HTTP 429) until the window has passed.",
  "**Transport security:** the website, the API, the database connection and the e-mail and model services are all reached over HTTPS or TLS.",
  "**Secret key check:** the server refuses to start in production if the session secret is shorter than 32 characters or is an example value.",
  "**Deactivation:** every request checks that the account is still active, so a deactivated account is signed out immediately and cannot log in again until reactivated.",
  "**Platform administrator:** a separate role stored on the user, checked on the server for every /admin request (non-administrators receive HTTP 403). The first administrator is set in the server configuration (ADMIN_EMAILS); others can only be promoted by an administrator. Administrators cannot act on their own account, the last administrator cannot be removed, and every action is written to the audit log.",
]);

H2("4.8 Boundary Conditions");
BUL([
  "**Start-up:** the API opens a database connection pool, optionally starts the scheduler, and starts the persistent analysis worker process.",
  "**Shut-down:** the worker is stopped gracefully and the pool is closed.",
  "**Ingestion failure:** quota exhaustion waits until the quota resets at midnight Pacific time; rate limits and network errors are retried with exponential back-off (30 s, 2 min, 8 min, 32 min; at most 3 attempts); not-found or forbidden errors are not retried. A cursor allows resuming mid-collection.",
  "**Worker failure:** if the worker exits unexpectedly it is restarted; runs that stop sending heartbeats for 10 minutes are marked stale; runs are claimed with `FOR UPDATE SKIP LOCKED` so two workers never process the same run. A run that reaches its batch limit while comments are still waiting queues a follow-up run, so analysis continues until every comment is processed.",
  "**Interrupted collection:** a source that stays queued for more than 10 minutes or collecting for more than 45 minutes (for example after a server restart) is reported as failed, so the user can start it again instead of seeing \"running\" forever.",
  "**E-mail failure:** e-mails are sent in the background after the request has been answered; sending errors are logged and never break the request that triggered them (registration still succeeds), and the user can request the e-mail again.",
  "**Idle services:** on the free plans the API and the database pause after a period without requests and resume on the next one, which can take up to about a minute. The web application waits up to 60 seconds and then shows *The server took too long to respond. It may be waking up after a pause*.",
  "**Model failure:** model-loading and inference errors are logged as errors with the model name (added in this project, Section 5.5).",
]);

H2("4.9 Object Design");
H3("4.9.1 Trade-offs and Conventions");
BUL([
  "**Buy vs. build:** pretrained models are reused instead of training new ones; only the Amharic model is fine-tuned on a small labelled set, which gives most of the accuracy gain for minutes of training instead of days.",
  "**Built-in vs. external AI summary:** summaries are written by rules from the system's own statistics instead of an external language model, trading some fluency for zero cost, offline operation, privacy and identical output for identical data.",
  "**Raw SQL vs. ORM:** the backend uses asyncpg with hand-written SQL in repository modules for full control over aggregation queries and job-claiming locks.",
  "**Batching:** comments are analysed in batches so models process several texts per call.",
  "**Naming:** Python modules use snake_case; classes use PascalCase; database tables are plural snake_case; API paths are resource-oriented (for example `/workspaces/{id}/sources`).",
  "**Errors:** HTTP errors return JSON with a `detail` field; background failures are logged and recorded on job rows.",
]);
H3("4.9.2 Packages");
TABLE("Backend and frontend packages",
  ["Package", "Contents", "Depends on"],
  [
    ["app.routes", "HTTP endpoints (auth, social accounts, workspaces, sources, ingestion, admin)", "services, models, middleware"],
    ["app.middleware", "Current-user (server-side session), administrator and workspace-role dependencies; Origin check against cross-site requests", "services, db"],
    ["app.models", "Pydantic request/response and domain models", "—"],
    ["app.services", "Repositories (SQL), OAuth, e-mail (SMTP), source resolver, built-in summary, admin repository", "db, models"],
    ["app.services.analysis_pipeline", "Preprocessing, language detection, spam, sentiment, clustering, experimental vision modules", "transformers, scikit-learn"],
    ["app.ingestion", "YouTube client, normalizer, pipelines, retry logic", "services, db"],
    ["app.workers", "Analysis worker and its supervisor", "analysis_pipeline, services, db"],
    ["app.scheduler", "APScheduler jobs", "ingestion, services"],
    ["app.db", "Connection pool and migration runner", "asyncpg"],
    ["frontend", "Next.js pages, components, contexts, API client, translations", "backend REST API"],
  ], [2.2, 3.4, 1.6]);
H3("4.9.3 Class Interfaces");
FIG("class.png", "Class diagram of the main backend components", 6.3);
TABLE("Interfaces of key classes and modules",
  ["Class / module", "Public operations", "Description"],
  [
    ["YouTubeClient", "get_channel_videos(), get_video_details(), get_comment_threads(), get_channel_info()", "Wraps YouTube Data API v3 calls with retries and quota accounting; raises QuotaExceededError, RateLimitError, CommentsDisabledError"],
    ["post_pipeline / comment_pipeline", "run_post_ingestion(config), run_comment_ingestion(config)", "Collect videos and comments page by page, save cursors, return an IngestionResult"],
    ["TextProcessingPipeline", "process_comment(text), process_and_cluster_batch(texts, aspects)", "Runs cleaning, language detection, spam, sentiment and clustering for a batch"],
    ["SentimentAnalyzer", "analyze_batch(texts, aspects, languages)", "Routes each text to the Amharic or English model and matches aspects"],
    ["language_detection", "detect_language(text), is_romanized_amharic(text), romanized_amharic_score(text)", "Returns language code (am, am-latn, en, …) and confidence"],
    ["SpamDetector", "detect_spam(text)", "Heuristic score; spam if score > 0.6"],
    ["TopicClusterer", "cluster(texts), extract_top_words_per_cluster()", "TF-IDF (1–2-grams) and k-means (k ≤ 5)"],
    ["analysis_worker", "run_worker(), process_batch()", "Claims runs, analyses comments, updates aggregates and alerts"],
    ["AnalysisWorkerManager", "start(), stop()", "Starts, monitors and restarts the worker process"],
    ["alert_repository", "create_alert_if_not_open(), resolve_open_alerts_for_condition(), acknowledge_alert(), resolve_alert()", "Alert life cycle"],
    ["builtin_summary", "collect_source_stats(source_id), build_summary(name, stats, aspects)", "Writes the source summary from statistics; needs at least 5 analysed comments"],
    ["source_resolver", "resolve_channel_url(url), extract_video_id(url), resolve_video_url(url)", "Recognises channel and video links and resolves them with the YouTube API"],
    ["admin routes / admin_repository", "overview(), list_users(), deactivate(), reactivate(), verify(), send_reset(), make_admin(), remove_admin(), delete_user(), audit_log()", "Platform administration with safety rules and audit logging"],
  ], [1.8, 2.7, 2.5]);
H3("4.9.4 REST API Interface");
TABLE("Main REST API endpoints",
  ["Method and path", "Purpose"],
  [
    ["POST /auth/register, /auth/login, /auth/logout; GET /auth/me", "Account and session (registration requires accept_terms)"],
    ["POST /auth/onboarding/skip-youtube", "Skip connecting YouTube during onboarding"],
    ["GET /auth/sessions; POST /auth/sessions/revoke-others; DELETE /auth/sessions/{id}", "Signed-in devices and sign-out"],
    ["GET, POST /auth/verify-email; POST /auth/resend-verification, /auth/forgot-password, /auth/reset-password, /auth/change-password", "Verification and password recovery"],
    ["GET /social-accounts/youtube/connect-url; GET /auth/youtube/callback", "Connect YouTube via OAuth"],
    ["GET, POST /workspaces; GET, PATCH, DELETE /workspaces/{id}", "Workspace management"],
    ["GET, POST, DELETE /workspaces/{id}/members", "Members and roles"],
    ["GET, POST /workspaces/{id}/sources; PATCH, DELETE …/sources/{sid}", "Sources and limits"],
    ["POST /workspaces/{id}/sources/{sid}/ingest; GET /workspaces/{id}/sources-progress", "Run ingestion now; live progress of every source"],
    ["GET, POST /workspaces/{id}/sources/{sid}/absa-summary", "Read or generate the built-in summary"],
    ["GET, POST, PATCH, DELETE /workspaces/{id}/aspects", "Aspects"],
    ["POST /workspaces/{id}/analysis/run, …/analysis/reanalyze; GET …/analysis/status", "Analysis runs"],
    ["GET /workspaces/{id}/dashboard, /analytics, /comments, /summaries, /aspect-examples", "Results"],
    ["GET /workspaces/{id}/alerts; POST …/alerts/{aid}/acknowledge, …/resolve", "Alerts"],
    ["GET, PATCH /workspaces/{id}/alert-settings, /brand-profile; POST /brand-aliases", "Settings"],
    ["GET /admin/overview, /admin/users, /admin/audit-log; POST /admin/users/{uid}/{action}; DELETE /admin/users/{uid}", "Platform administration (administrators only)"],
    ["GET /health, /status", "Health and diagnostics"],
  ], [3.8, 3.2]);
P("The full list of 75 endpoints is generated automatically and available at the `/docs` path of the API server.");

// =================================================================== CHAPTER 5
H1("Chapter 5: Implementation");
H2("5.1 Development Environment and Technology Stack");
TABLE("Technology stack with versions used",
  ["Layer", "Technology", "Version", "Role"],
  [
    ["Backend language", "Python", "3.12.16", "Backend, pipelines and worker"],
    ["Web framework", "FastAPI / Uvicorn", "0.162 / 0.54", "REST API and ASGI server"],
    ["Database driver", "asyncpg", "0.32", "Asynchronous PostgreSQL access"],
    ["Database", "PostgreSQL", "17.9", "Persistent storage"],
    ["Scheduling", "APScheduler", "3.11", "Periodic jobs"],
    ["Deep learning", "PyTorch / Hugging Face Transformers", "2.15 / 5.22", "Running pretrained models"],
    ["Machine learning", "scikit-learn", "1.9", "TF-IDF and k-means"],
    ["Language ID", "langdetect", "1.0.9", "Statistical fallback language detection"],
    ["Security", "bcrypt, itsdangerous", "5.0 / 2.2", "Password hashing, signed cookies"],
    ["Frontend", "Next.js / React / TypeScript", "16.2 / 19.2 / 5", "Web application"],
    ["Styling and charts", "Tailwind CSS / Recharts", "4.2 / 3.8", "Layout, theme, charts"],
    ["E-mail", "Brevo API (online); smtplib + certifi (development)", "v3 / stdlib", "Verification and reset e-mails, sent in the background"],
    ["Hosting", "Vercel / Render / Neon", "—", "Web application / API / managed PostgreSQL (Section 4.5)"],
    ["Model storage", "Hugging Face Hub (private repository)", "—", "Copy of the fine-tuned model"],
    ["Source control", "Git / GitHub", "—", "Versioning and automatic deployment"],
    ["Testing", "pytest, unittest", "9.2", "Automated tests"],
  ], [1.6, 2.2, 1.3, 2]);

H2("5.2 Pretrained Models");
P("No model was trained from scratch. The models are pretrained by their authors and downloaded once from the Hugging Face hub; training models for Ethiopian languages from scratch would need far more labelled data and compute than the project had (Section 7.3). The Amharic model was, however, **fine-tuned** on the team's own labelled comments (Section 5.8); the fine-tuned copy (`models/afroxlmr-smmci`) replaces the original in the system, which falls back to the original if the folder is missing.");
TABLE("Pretrained models used in the analysis pipeline",
  ["Model", "Task in SMMCI", "Training data (by original authors)", "Labels"],
  [
    ["cardiffnlp/twitter-roberta-base-sentiment-latest [8]", "Sentiment of English comments", "Tweets; TweetEval sentiment", "negative, neutral, positive"],
    ["Davlan/afrisenti-twitter-sentiment-afroxlmr-large [10][11], fine-tuned by the team", "Sentiment of every non-English comment: Amharic (Ge'ez), Romanized Amharic, Afaan Oromo, emoji only", "AfriSenti tweets in 14 African languages incl. Amharic; then 1,029 labelled YouTube comments (Section 5.8)", "positive, neutral, negative"],
    ["langdetect [15]", "Fallback language identification", "Wikipedia-based character n-gram profiles", "ISO language codes"],
    ["TF-IDF + k-means (scikit-learn)", "Topic clustering", "Unsupervised; fitted on each batch", "Cluster id + keywords"],
  ], [2.5, 1.9, 1.7, 1.1]);

H2("5.3 Algorithms");
H3("5.3.1 Resumable Comment Ingestion");
CODE(`FOR each video of the source (newest first, up to max_videos):
    (page_token, fetched) <- load_cursor(video)
    REPEAT
        page <- YouTube.commentThreads.list(video, page_token, 100)
        comments <- normalise(page)              # top-level + replies, HTML stripped
        insert comments, skipping existing youtube_comment_id
        page_token <- page.nextPageToken ; save_cursor(video, page_token)
    UNTIL page_token is empty OR fetched >= max_comments_per_video
    clear_cursor(video) ; mark video ingested
queue an analysis run for the workspace`);
H3("5.3.2 Analysis Worker Loop");
CODE(`LOOP forever:
    run <- claim oldest queued run   (UPDATE ... FOR UPDATE SKIP LOCKED)
    WHILE pending comments remain AND batches < max_batches:
        batch <- fetch pending comments (batch_size)
        IF require_brand_mention: split batch into brand / non-brand
            non-brand -> neutral, skipped
        results <- TextProcessingPipeline.process_and_cluster_batch(batch)
        store labels, scores, topics and aspect scores
    refresh aspect summaries ; evaluate alert rules ; mark run completed
    IF batches = max_batches:            # comments may still be waiting
        queue a follow-up run for the same workspace
    sleep(poll_interval)`);
H3("5.3.3 Language Detection with Romanized Amharic (team contribution)");
CODE(`detect_language(text):
    IF text empty                         -> ("unknown", 0)
    IF > 10% of characters are Ethiopic   -> ("am", 1.0)
    words  <- Latin words, apostrophes dropped, repeated letters squeezed (tebarekuuu -> tebareku)
    strong <- words in AMHARIC_WORDS (about 290) or starting with an AMHARIC_STEM (about 60)
    hits   <- strong + weak words (new, set, min ... also English) IF strong > 0
    passes(n, strong, hits) = (n <= 3 AND hits >= 1)
                              OR (strong >= 2 AND (hits >= 3 OR hits/n >= 0.25))
    IF passes for Amharic or for OROMO_WORDS -> the language with the higher share ("am-latn" or "om")
    IF <= 6 words, all common English words except at most one name -> ("en", 0.9)
    ELSE -> langdetect(text) with a fixed random seed (same answer on every run)`);
P("The first version of this step (about 90 words) still missed many real comments. On the 4,857 comments of Section 5.7 the word list was extended from the comments themselves, Afaan Oromo detection was added and the random behaviour of langdetect was fixed. Words that are also English (for example *new*, which means *is* in Amharic) only count together with a clearly Amharic word, so *New song* stays English while *Yabede new* is Amharic.");
TABLE("Effect of the extended language detection on the 4,857 stored comments",
  ["Detected language", "Before", "After"],
  [["Amharic, Ge'ez script (am)", "2,121", "2,116"],
   ["Romanized Amharic (am-latn)", "68", "176"],
   ["English (en)", "856", "1,180"],
   ["Afaan Oromo (om)", "0", "84"],
   ["Unrelated languages reported by langdetect (so, pl, af, sw, id …)", "1,027", "511"],
   ["No words (emoji only)", "785", "790"]],
  [4, 1.5, 1.5]);
H3("5.3.4 Sentiment Routing");
CODE(`FOR each comment:
    text <- remove URLs and @handles; KEEP emoji and capital letters
    IF language = en:
        send to Twitter-RoBERTa
    ELSE:                                   # am, am-latn, om, emoji only, other
        send to the fine-tuned AfroXLMR model
    label <- class with highest probability ; confidence <- that probability
    score <- +confidence (positive), -confidence (negative), 0 (neutral)`);
H3("5.3.5 Alert Evaluation");
CODE(`FOR each source changed in this run:
    n <- analysed comments ; IF n < min_comments (default 10): skip
    IF negative% > 40  -> create "high negative sentiment" alert if none open
    IF mean score < -0.35 -> create "low average sentiment" alert if none open
    IF spam% > 25      -> create "spam spike" alert if none open
    conditions that are healthy again -> resolve their open alerts`);

H3("5.3.6 Channel or Video Link Detection");
CODE(`add_source(url):
    video_id <- first match of  youtube.com/watch?...v=ID | youtu.be/ID | /shorts/ID | /live/ID | /embed/ID
    IF video_id found:
        IF this workspace already has a source for video_id -> reject "already a source"
        create source (type = video, 1 video, up to 1000 comments)
        videos.list(video_id)  (1 quota unit) -> title, channel ; start collecting now
    ELSE:
        create source (type = channel) ; resolve @handle, /channel/, /c/ or /user/`);
H3("5.3.7 Built-in Summary");
CODE(`build_summary(source, stats, aspects):
    IF stats.total < 5 -> "Not enough analysed comments"
    sentence 1: total, dominant sentiment, positive / neutral / negative %
    sentence 2: positive vs negative ratio ("by about 2.7 to 1", or "may need attention")
    IF neutral % >= 60: explain that many comments carry no clear opinion
    IF some aspects mentioned: most discussed, most praised, most criticised aspect
    ELSE: say that none of the tracked aspects is mentioned
    language mix (Amharic, Romanized Amharic, English, other/unidentified) ; spam share`);
H3("5.3.8 Source Progress Stage");
CODE(`stage(source):
    IF run_state = queued AND age <= 10 min      -> "queued"
    IF run_state = collecting AND age <= 45 min  -> "collecting"   (count of comments so far)
    IF run_state is queued/collecting but older  -> "failed" (run stopped unexpectedly)
    IF run_state = failed                        -> "failed" + reason
    IF no comments                               -> "empty"
    IF analysed < total -> "analysing" if a run is queued or running, else "waiting"
    percent <- analysed / total ; ELSE "done" (100 %)`);
H3("5.3.9 Session Validation");
CODE(`login(email, password):
    IF 5 failed attempts for email in the last 15 minutes -> 429
    IF password wrong -> record failure, 401
    revoke the old session token (if any)              # session fixation
    token <- 32 random bytes ; store SHA-256(token), expires = now + 7 days
    cookie.sid <- token

current_user(request):
    token <- cookie.sid ; IF missing -> 401
    row <- session WHERE hash = SHA-256(token) AND not revoked
                     AND expires > now AND last_seen > now - 120 minutes
    IF row missing or account inactive -> clear cookie, 401
    update last_seen at most once a minute
    RETURN row.user_id (and is_admin for administrator checks)`);
H3("5.3.10 Aspect-Level Sentiment");
P("Aspects are detected with a lexicon of about 16 aspect groups (for example voice, song and music, video quality, presenter, content, price) in English, Amharic and Romanized Amharic. Amharic words are matched only at the start of a word, after common prefixes (በ, ለ, የ, ከ, ስለ, እንደ …), and the last letter may appear in any vowel form, so ፕሮግራም also matches ስለፕሮግራሙ while ብር (birr) no longer matches inside ገብርኤል. A comment is split into clauses at punctuation and contrast words (but, however, ግን, ነገር ግን, gin …); each aspect receives the sentiment of the clause that mentions it.");
CODE(`aspect_sentiment(comment, aspects):
    found <- aspects whose keywords appear in the comment ; IF none -> ["general opinion"]
    clauses <- split comment at . ! ? , and contrast words (but, ግን, gin ...)
    FOR each aspect in found:
        part <- clauses that mention the aspect
        IF one clause only OR general aspect OR aspect in every clause -> part <- whole comment
        sentiment(aspect) <- classify(part)       # same model as the comment
    RETURN aspect -> (label, confidence, scope = clause | comment)`);
P("Example (real models): *The voice is amazing but the video quality is bad* gives **voice: positive** and **video quality: negative**; the Amharic sentence *ድምፅሽ በጣም ቆንጆ ነው ግን ቪዲዮው ጥሩ አይደለም* gives the same result. Before this change every aspect copied the overall sentiment, and the default aspects did not match any real comment at all (D-19).");

H3("5.3.11 Password Strength Check");
P("The same rules are implemented twice: in the server (`app/services/password_policy.py`), where they are enforced, and in the web application (`frontend/lib/password-policy.ts`), where they drive the strength meter and the checklist under every new-password field. The list of common passwords includes generic ones (password, qwerty, iloveyou) and locally popular words (ethiopia, habesha, addis, selam, hilcoe). Before the comparison, common letter substitutions are undone (0→o, 1→i, 3→e, @→a, $→s), so *P@ssw0rd2024!* is recognised as *password*.");
CODE(`password_problems(password, email, name):
    problems <- []
    IF length < 8 OR length > 64 OR bytes > 72      -> add "length"     # bcrypt uses 72 bytes
    IF no uppercase / lowercase / digit / special    -> add that rule
    word <- lowercase(password) with 0->o 1->i 3->e @->a $->s ...
    core <- word without leading and trailing digits and symbols
    IF word OR core is in COMMON_WORDS               -> add "too common"
    IF a common word of 5+ letters makes up all but 4 characters -> add "too common"
    IF a character repeats 4 times OR 5 sequential characters (12345, abcde, qwert)
                                                     -> add "pattern"
    IF fewer than 5 different characters             -> add "pattern"
    IF the name or the e-mail name (4+ letters) appears in the password
                                                     -> add "personal"
    RETURN problems                                  # empty = accepted

strength(password):                                  # 0 very weak ... 4 strong
    IF problems -> 1 if 8+ characters with 3 character types, else 0
    score <- 2 ; +1 if 12+ characters ; +1 if 16+ characters (or 12+ with 10 different)
    RETURN score`);

H2("5.4 Code for Major Functionalities");
P("**Internal documentation.** The source code documents itself at several levels: 45 of the 57 backend modules begin with a comment or docstring that explains their purpose, 152 public functions have docstrings, and about 590 further comment lines explain individual decisions (for example why emoji are kept for the models, or why a reset link is checked before it is used). Every API endpoint carries a summary that appears in the automatically generated OpenAPI documentation at `/docs`, every configuration setting is explained in `.env.example` (Annex D), and 21 of the 22 database migrations start with a comment describing the change.");
P("The following excerpts are taken from the implemented source code. They show the parts the team designed or changed.");
P("**Configurable brand filter** (`app/workers/analysis_worker.py`). When `ANALYSIS_REQUIRE_BRAND_MENTION=false`, every comment is analysed:");
CODE(`for comment in comments:
    if not settings.analysis_require_brand_mention:
        relevant.append(comment)
        continue
    ws_id = comment["workspace_id"]
    brand_names = await _get_brand_names(ws_id)
    ...
    if _mentions_brand(combined_surface, brand_names):
        relevant.append(comment)
    else:
        irrelevant.append(comment)`);
P("**Romanized Amharic detection** (`app/services/analysis_pipeline/language_detection.py`):");
CODE(`def is_romanized_amharic(text: str) -> bool:
    words = _LATIN_WORD_RE.findall(text.lower())
    if not words:
        return False
    score = romanized_amharic_score(text)
    hits = round(score * len(words))
    # Short comments need one hit; longer ones need three hits, or two hits
    # making up a quarter of the words.
    if len(words) <= 3:
        return hits >= 1
    return hits >= 3 or (hits >= 2 and score >= 0.25)`);
P("**Signing out other devices after a password change** (`app/middleware/auth.py`):");
CODE(`session_version = request.session.get("pwv")
if session_version is not None and state["pwv"] is not None \\
        and state["pwv"] != session_version:
    request.session.clear()
    raise HTTPException(status_code=401,
                        detail="Your password was changed. Please log in again.")`);
P("**Continuing analysis until every comment is processed** (`app/workers/analysis_worker.py`):");
CODE(`if total_processed < args.batch_size * args.max_batches:
    return False          # the run finished everything it found
next_id, status = await queue_analysis_run_for_workspace(
    run["workspace_id"], run.get("workspace_name"))
return status == "queued"`);
P("**Visible model failures** (`app/services/analysis_pipeline/sentiment.py`). Previously a failed model load was printed and every Amharic comment silently became neutral; now it is logged as an error:");
CODE(`except Exception as exc:
    logger.exception(
        "Failed to load Amharic sentiment model %s; Amharic comments "
        "will be labelled neutral: %s",
        AMHARIC_SENTIMENT_MODEL_NAME, exc,
    )`);

H2("5.5 Improvements Made by the Team");
TABLE("Problems found during implementation and the solutions applied",
  ["Problem observed", "Effect", "Solution", "Files"],
  [
    ["Brand filter always on", "Comments not containing the channel name were marked neutral without analysis — 71 of 71 comments on the test channel", "New setting ANALYSIS_REQUIRE_BRAND_MENTION (default true; false for research)", "config.py, analysis_worker.py, .env.example"],
    ["Silent model failure", "Amharic model download failed once; all 17 Amharic comments became neutral with no error shown", "Errors logged with model name and stack trace", "sentiment.py"],
    ["Romanized Amharic misidentified", "langdetect labelled it Danish, Welsh, German, Estonian, Indonesian…; sent to English model", "New am-latn detection (≈90 words, 20 stems) routed to Amharic model; 17 new unit tests", "language_detection.py, sentiment.py, test_language_detection.py"],
    ["Low-contrast interface", "Many labels and badges unreadable after the light theme was introduced", "148 pale text classes darkened; two grey shades darkened globally", "15 frontend files, globals.css"],
    ["Inconsistent product name", "Old name shown in title, header, login, sign-up and footer", "Renamed to Social Media Monitoring (Amharic: የማህበራዊ ሚዲያ ክትትል)", "layout.tsx, login, signup, monitoring-shell.tsx, translations.ts"],
    ["No account recovery in the interface", "The backend had verification, reset and change-password endpoints, but there were no pages, so users could not use them", "Forgot / reset password and verify-e-mail pages, change password on Profile, unverified-e-mail banner", "frontend: forgot-password, reset-password, verify-email, account-security.tsx"],
    ["E-mails never delivered", "E-mail settings were never read from .env; the network blocked port 587; Python could not find its certificate file", "Settings read through the configuration; SMTP over SSL on port 465; certificates from certifi", "config.py, services/email.py, .env.example"],
    ["Old sessions survived a password change", "A stolen session stayed valid for up to 7 days after a reset", "Password version stored in the session and checked on every request", "middleware/auth.py, routes/auth.py, auth_repository.py"],
    ["No way to manage accounts", "Deleting an account required editing the database by hand", "Platform administrator role, admin dashboard and audit log", "migration 017, routes/admin.py, admin_repository.py, admin page"],
    ["Account deletion failed", "sources.added_by was NOT NULL although set to NULL on delete", "Column made nullable in migration 017", "017_add_platform_admin.sql"],
    ["Only whole channels could be monitored", "Specific popular videos could not be analysed; each channel run costs about 200+ quota units", "Single video links as sources (about 2 quota units)", "migration 018, source_resolver.py, post_pipeline.py, Sources page"],
    ["Analysis stopped after 50 comments", "After collection only one capped run was queued; the rest kept a temporary keyword label (mostly neutral) because the scheduler was off", "Capped runs now queue a follow-up run", "analysis_worker.py"],
    ["Misleading summaries", "The comment-page \"AI summary\" counted only the 20 comments on screen; the Analytics AI summary always failed without an external AI key and hid the error", "Counts over all matching comments; built-in rule-based summary; errors shown", "comments page, builtin_summary.py, analytics page"],
    ["No progress feedback", "After Run now nothing showed whether work was running; the header always said \"Live ingest: Active\"", "Run states, progress endpoint, progress bar per source, real header indicator", "migration 019, source-progress.tsx, monitoring-shell.tsx"],
    ["Aspects never matched", "The default aspect names came from an unused module, so 0 comments had an aspect; every aspect copied the overall sentiment", "Multilingual aspect lexicon, Amharic prefix and vowel-form matching, clause-level aspect sentiment", "aspect_text.py, sentiment.py, test_aspect_sentiment.py"],
    ["Wrong 'price' mentions", "ብር (birr) matched inside ገብርኤል and ለትብብር; ውድ also means 'dear': 16 prayers and slogans counted as price comments", "Word-start matching after Amharic prefixes; ambiguous words removed (16 → 0)", "aspect_text.py"],
    ["Romanized Amharic and Oromo still missed", "About half of Romanized Amharic and all Afaan Oromo comments were reported as Somali, Polish, Indonesian…; results changed between runs", "Word list extended from real comments, Oromo detection, short-English rule, fixed random seed; 725 comments re-analysed", "language_detection.py"],
    ["Emoji deleted before sentiment", "The cleaning step removed emoji and capitals, so ❤❤❤ became empty and neutral; 2,356 of 4,857 comments were neutral", "Models receive lightly cleaned text with emoji and case kept", "text_processing_pipeline.py"],
    ["Low accuracy for Romanized Amharic", "41.8% accuracy against the human labels", "Amharic model fine-tuned on 1,029 own labelled comments; test accuracy 72.0% (Section 5.8)", "scripts/finetune_sentiment.py, sentiment.py, config.py"],
    ["Sessions could not be ended", "Logout only deleted the browser cookie; a copied cookie stayed valid for 7 days; unlimited password guessing", "Server-side sessions with idle timeout, device list, Origin check and login lockout", "migration 020, session_store.py, security.py, account-security.tsx"],
  ], [1.6, 2.1, 2.1, 1.4]);

H2("5.6 Results on Real Data");
P("Two real datasets were used. **Dataset 1:** the system was run end to end on the YouTube channel of an Ethiopian gospel music label. One video and **71 comments** (68 top-level comments and their replies) were collected. The comments are a realistic Ethiopian mix: Amharic in Ge'ez script, Romanized Amharic, English and emoji-only reactions. Most are condolence and blessing messages for the singer. The pipeline was run three times on the same comments.");
TABLE("Sentiment labels across the three runs (71 comments)",
  ["Run", "Configuration", "Positive", "Neutral", "Negative", "Comments analysed by a model"],
  [
    ["1", "First version (brand filter on)", "0", "71", "0", "0 of 71"],
    ["2", "Brand filter off; Amharic model failed silently", "16", "54", "1", "71, but Amharic labels were fallback neutrals"],
    ["3", "Model fixed + Romanized Amharic detection", "32", "34", "5", "71 of 71"],
  ], [0.5, 2.6, 0.9, 0.9, 0.9, 2]);
TABLE("Language detection before and after the Romanized Amharic step",
  ["Detected language", "Before", "After"],
  [
    ["Amharic, Ge'ez script (am)", "17", "17"],
    ["Romanized Amharic (am-latn)", "0", "17"],
    ["English (en)", "11", "10"],
    ["Emoji only (unknown)", "14", "14"],
    ["Unrelated languages (da, cy, de, et, id, tr, pl …)", "29", "13"],
  ], [4, 1.5, 1.5]);
TABLE("Sentiment by language after the improvements",
  ["Language", "Positive", "Neutral", "Negative", "Total"],
  [["Amharic (Ge'ez)", "11", "4", "2", "17"], ["Romanized Amharic", "5", "10", "2", "17"], ["English", "9", "0", "1", "10"]],
  [2.5, 1.1, 1.1, 1.1, 1.1]);
FIG("results.png", "Results on 71 real comments: labels per run, language detection, sentiment by language", 6.3);
TABLE("Example outputs after the improvements",
  ["Comment (language)", "Label", "Confidence", "Observation"],
  [
    ["ድንቅ ስራ ስርተሺ … መልካም እርፈት ይሁንልሺ (am)", "positive", "0.99", "Correct"],
    ["የኛ ቡርክ ማኪ ጌታ ይባርክሽ መዝሙርሽ በጸጋ የተሞሉ ናቸው (am)", "positive", "0.98", "Correct"],
    ["ምን እደምል አላቅም በጣም አዝኛለው (am)", "negative", "0.78", "Correct (sadness)"],
    ["ሌለ መዝሙር ብትሞክሪ ይሻላል (am)", "positive", "0.84", "Incorrect – criticism read as praise"],
    ["Betam des yelale tebarekuuuuu (am-latn)", "positive", "0.90", "Correct"],
    ["Betam des ylale brtu (am-latn)", "neutral", "0.65", "Should be positive"],
    ["Why does this mezmur feel so sad (en)", "negative", "0.87", "Correct"],
    ["Amen blessed you this is an amazing song (en)", "positive", "high", "Correct"],
  ], [3.2, 0.9, 1, 2]);
H3("5.6.1 Discussion");
BUL([
  "Fixing the pipeline doubled the usable signal: positive labels rose from 16 to 32 and negative from 1 to 5, while neutral fell from 76% to 48%. Before the fixes, \"neutral\" mostly meant *not analysed*.",
  "Romanized Amharic was **24% of the comments** (17 of 71). Without the new detection step it was invisible to the Amharic model.",
  "Amharic in Ge'ez script is classified reasonably well. Romanized Amharic remains the weak point: 10 of 17 such comments were labelled neutral, often with low confidence, because the Amharic model was trained mainly on Ge'ez script.",
  "Condolence comments are inherently ambiguous: they express sadness (negative emotion) and love and praise toward the artist (positive attitude). This affects any sentiment model and should be addressed in the annotation guidelines of future work.",
  "**Caveat:** these figures are model outputs, not accuracy measurements. Accuracy against human labels is reported in Section 5.7.",
]);
H3("5.6.2 Dataset 2: Two News and Interview Videos");
P("**Dataset 2** was collected with the new single-video sources: an interview with a well-known Ethiopian journalist and a news video with a statement by a public figure, both published by Ethiopian channels. Together they gave **368 comments**, all analysed by the models. Each video cost about 2 YouTube quota units, compared with about 200 or more for a channel run.");
TABLE("Dataset 2: sentiment per video (all comments analysed by the models)",
  ["Source (video link)", "Comments", "Positive", "Neutral", "Negative"],
  [["Interview with a journalist", "216", "124 (57%)", "79 (37%)", "13 (6%)"],
   ["News video with a statement by a public figure", "152", "71 (47%)", "55 (36%)", "26 (17%)"],
   ["**Total**", "**368**", "**195 (53%)**", "**134 (36%)**", "**39 (11%)**"]],
  [3, 1, 1.1, 1.1, 1.1]);
TABLE("Dataset 2: sentiment by detected language",
  ["Detected language", "Comments", "Positive", "Neutral", "Negative"],
  [["Amharic, Ge'ez script (am)", "231 (63%)", "153", "47", "31"],
   ["English (en)", "48 (13%)", "30", "13", "5"],
   ["Romanized Amharic (am-latn)", "15 (4%)", "6", "7", "2"],
   ["Emoji only or no words (unknown)", "36 (10%)", "0", "36", "0"],
   ["Other languages reported by langdetect (cy, sq, so, tr, no …)", "38 (10%)", "6", "31", "1"]],
  [3.2, 1.2, 0.9, 0.9, 0.9]);
TABLE("Effect of the analysis-continuation fix on the 152-comment video",
  ["State", "Comments labelled by the models", "Positive", "Neutral", "Negative"],
  [["Before the fix (one capped run)", "50 of 152 (102 kept the temporary keyword label)", "34", "114", "4"],
   ["After the fix (follow-up runs)", "152 of 152", "71", "55", "26"]],
  [2.2, 2.6, 0.8, 0.8, 0.8]);
TABLE("Dataset 2: example outputs",
  ["Comment (detected language)", "Label", "Confidence", "Observation"],
  [
    ["የልጅነታችን ድምቀት (am)", "positive", "0.95", "Correct (\"the brightness of our childhood\")"],
    ["የኔ ጀግና እናትት (am)", "positive", "0.99", "Correct"],
    ["መፅሐፉን የት ላግኘው? (am)", "neutral", "0.97", "Correct (a question)"],
    ["ዘሜ ብጣዕሚ መሳጢ ሓሳብ እዩ … (am)", "positive", "0.90", "Label plausible, but the comment is **Tigrinya**, not Amharic"],
    ["Eduya gata yimesgen (am-latn)", "neutral", "0.57", "Should be positive (\"praise the Lord\")"],
    ["God bless you edu (cy)", "positive", "—", "Label correct, language wrongly detected as Welsh"],
    ["❤❤❤❤🎉 (unknown)", "neutral", "0.00", "Should be positive; emoji are not interpreted"],
  ], [3.1, 0.9, 1, 2.2]);
BUL([
  "Amharic in Ge'ez script dominates real Ethiopian comments (63%), and clear Amharic praise and questions are classified well.",
  "Fixing the analysis continuation changed the picture completely: before the fix the video looked 75% neutral, but most of those labels were temporary keyword labels, not model output. Only comments that the models have analysed (progress 100%) should be used for evaluation.",
  "Two weaknesses remain visible: **emoji-only comments** (10%) are always neutral, and **short Latin-script comments** are often reported as unrelated languages (10%). Romanized Amharic is again the hardest category for the model.",
  "Tigrinya comments are treated as Amharic, because both use Ge'ez script. This is recorded as an open defect and motivates the future work on Tigrinya.",
  "**Caveat:** as for Dataset 1, these are model outputs, not accuracy figures; see Section 5.7.",
]);

H2("5.7 Accuracy Evaluation against Human Labels");
H3("5.7.1 Dataset");
P("To measure accuracy, comments were collected from nine sources with the single-video feature: three popular Ethiopian music videos (Gurage, Wolaita and Afaan Oromo songs), a stand-up comedy show, two interview programmes, a book-launch interview with the Prime Minister, a news video and the gospel music channel of Dataset 1. In total **4,857 comments** were collected and analysed; after removing identical comments, 4,266 remained. A stratified sample of **1,500 comments** was exported for labelling (Amharic 668, English 368, Romanized Amharic 171, other 293), together with a fixed split into training (1,051), validation (225) and test (224) parts for the future fine-tuning work. Author names were not exported and @-mentions were replaced by @user.");
H3("5.7.2 Labelling Procedure");
P("Each of the three team members received an identical labelling sheet (A, B and C) without the system's labels, together with a written guideline (Annex E). Each comment received a sentiment label (positive, neutral, negative or skip) and a language label. The guideline fixes the difficult cases, for example: condolences and blessings are positive (supportive attitude), mixed comments take the dominant part, usually the one after *but / ግን*, and emoji-only comments are judged by the emoji. Every label was reviewed by the annotators before scoring. The **gold label** of a comment is the label chosen by at least two of the three annotators; comments without a majority were excluded. Accuracy is computed against the gold labels with scikit-learn (`scripts/score_labels.py`).");
H3("5.7.3 Agreement between Annotators");
TABLE("Agreement between the three annotators",
  ["Pair / measure", "Comments compared", "Kappa", "Interpretation"],
  [["A – B (Cohen)", "1,461", "0.740", "substantial"],
   ["A – C (Cohen)", "1,470", "0.772", "substantial"],
   ["B – C (Cohen)", "1,451", "0.827", "almost perfect"],
   ["All three (Fleiss)", "1,451", "**0.776**", "substantial"],
   ["All three, test part only (Fleiss)", "217", "0.718", "substantial"]],
  [2.6, 1.6, 1, 1.6]);
P("1,472 comments received a gold label (positive 1,130, neutral 247, negative 95); 13 had no majority and 15 were skipped as unreadable or spam. Positive comments dominate, which is typical for Ethiopian YouTube audiences of music and personalities.");
H3("5.7.4 Sentiment Accuracy");
TABLE("Sentiment accuracy against the gold labels",
  ["Language group", "Comments", "Accuracy", "Macro-F1", "Test part: accuracy (comments)"],
  [["English", "366", "**85.5%**", "0.760", "90.9% (55)"],
   ["Amharic, Ge'ez script", "657", "**72.6%**", "0.616", "67.7% (99)"],
   ["Romanized Amharic", "170", "**41.8%**", "0.343", "40.0% (25)"],
   ["Other (Afaan Oromo, emoji only, other languages)", "279", "32.3%", "0.202", "43.2% (44)"],
   ["**All**", "**1,472**", "**64.6%**", "**0.569**", "**65.5% (223)**"]],
  [2.8, 1, 1, 1, 1.8]);
TABLE("Precision, recall and F1 per class (all languages)",
  ["Class", "Precision", "Recall", "F1", "Gold comments"],
  [["positive", "0.950", "0.618", "0.749", "1,130"], ["neutral", "0.320", "0.842", "0.464", "247"], ["negative", "0.517", "0.474", "0.495", "95"]],
  [1.6, 1.2, 1.2, 1.2, 1.4]);
FIG("evaluation.png", "Accuracy per language group and confusion matrix against the human gold labels (1,472 comments)", 6.4);
H3("5.7.5 Language Detection Accuracy");
TABLE("Language detection against the annotators' language labels",
  ["Language (human label)", "Comments", "Detected correctly"],
  [["Amharic, Ge'ez script", "614", "100.0%"], ["English", "389", "90.5%"], ["Romanized Amharic", "209", "78.5%"], ["Afaan Oromo", "36", "61.1%"], ["**All four**", "**1,248**", "**92.3%**"]],
  [3, 1.4, 1.6]);
P("Emoji-only (114) and mixed-language (55) comments are not counted, because the system has no separate code for them.");
H3("5.7.6 Discussion");
BUL([
  "**English and Amharic in Ge'ez script work reasonably well** (85.5% and 72.6%) with the original models.",
  "**The system says neutral too often.** 403 of the 1,130 positive comments were labelled neutral (neutral recall 0.84 but precision 0.32). The largest single cause is emoji: of 115 emoji-only comments the annotators labelled 84 positive, but the system labelled 114 neutral (D-18).",
  "**Romanized Amharic is the main weakness** (41.8%). The Amharic model was trained mainly on Ge'ez script; even when such comments are correctly routed to it, many are labelled neutral. This is the strongest argument for fine-tuning the model on our own labelled comments, which was done in Section 5.8.",
  "**Negative comments are rare and hard** (95 of 1,472; F1 0.50). Political sarcasm and insults such as *banda* are often missed.",
  "**The labels are reliable enough to judge the system**: agreement between the annotators (Fleiss' κ 0.776) is clearly higher than the system's agreement with them.",
  "These figures describe the system **before** the improvements of Section 5.8.",
]);

H2("5.8 Improving Accuracy: Emoji Fix and Fine-Tuning");
H3("5.8.1 Root Cause: Emoji Were Deleted");
P("Investigating why so many comments were labelled neutral showed that the text-cleaning step removed every character that is not a letter, digit or basic punctuation **before** sentiment analysis, and lowercased the rest. An emoji-only comment such as ❤❤❤ became an empty string and was always neutral, and *Wow ❤❤ 🙏* reached the model as *wow*. Both sentiment models were trained on social-media text and use emoji and capitals as strong signals. The models now receive lightly cleaned text (URLs and @-mentions removed, emoji and case kept); language detection, topics and storage still use the fully cleaned text.");
H3("5.8.2 Fine-Tuning Method");
P("Fine-tuning continues the training of an existing model on a small, task-specific dataset. The AfroXLMR-large sentiment model (560 million parameters, 24 layers) was fine-tuned on the **training part** of the gold labels (1,029 comments in all languages: 792 positive, 175 neutral, 62 negative). To fit the memory of a laptop and to limit over-fitting on so few examples, the word embeddings and the lower 16 layers were frozen and only the top 8 layers and the classifier were trained (102 million parameters). Because 77% of the comments are positive, the loss was weighted by the inverse square root of each class's frequency. The best epoch was chosen on the **validation part** (220 comments); the **test part** (223 comments) was used only once, for the final comparison. Training took about 3 minutes on the team's laptop (Apple M2 Pro, 16 GB).");
TABLE("Fine-tuning settings",
  ["Setting", "Value"],
  [["Base model", "Davlan/afrisenti-twitter-sentiment-afroxlmr-large"],
   ["Trained layers", "Top 8 of 24 encoder layers + classifier (102M of 560M parameters)"],
   ["Optimiser / learning rate", "AdamW, 2 × 10⁻⁵, linear decay with 10% warm-up, weight decay 0.01"],
   ["Batch size / maximum length / epochs", "8 / 128 tokens / up to 12, stopped after 3 epochs without improvement on validation"],
   ["Class weights (positive, neutral, negative)", "0.45, 0.95, 1.60"],
   ["Scripts", "scripts/finetune_sentiment.py, scripts/evaluate_sentiment.py"]],
  [2.6, 4.4]);
P("Two training runs were made. The first ran for a fixed 6 epochs and was still improving at the end (best validation macro-F1 0.750 at epoch 6). The second allowed up to 12 epochs with early stopping; its best epoch was the second (Table " + (tables.length + 1) + "). Because the second run scored higher on the validation part, it became the system's model; the first is kept as a fallback. Only after this choice was the test part evaluated.");
TABLE("Validation results per epoch (second run, the model used by the system)",
  ["Epoch", "Training loss", "Validation accuracy", "Validation macro-F1"],
  [["0 (original model)", "–", "79.5%", "0.626"], ["1", "0.594", "78.6%", "0.660"], ["**2 (chosen)**", "0.464", "**90.0%**", "**0.776**"],
   ["3", "0.369", "85.5%", "0.678"], ["4", "0.244", "86.8%", "0.702"], ["5 (stopped)", "0.215", "87.7%", "0.712"]],
  [1.8, 1.6, 1.8, 1.8]);
P("Validation results jump between epochs because the validation part is small (220 comments). For the whole system, sending the Afaan Oromo, emoji-only and other non-English comments to the fine-tuned model scored the same on validation as keeping them on the English model (macro-F1 0.762 both); the system sends them to the fine-tuned model, as chosen in the first run.");
H3("5.8.3 Results on the Test Comments");
TABLE("Accuracy on the 223 test comments that were not used for training or model selection",
  ["Set-up", "All", "Macro-F1", "English (55)", "Amharic Ge'ez (99)", "Romanized Amharic (25)", "Other (44)"],
  [["Before: emoji deleted, original models", "65.9%", "0.592", "90.9%", "67.7%", "40.0%", "45.5%"],
   ["Emoji kept, original models", "73.5%", "0.596", "87.3%", "72.7%", "44.0%", "75.0%"],
   ["Emoji kept, fine-tuned model, first run", "81.6%", "0.666", "87.3%", "82.8%", "72.0%", "77.3%"],
   ["**Emoji kept, fine-tuned model, second run (system now)**", "**83.4%**", "**0.718**", "87.3%", "**86.9%**", "**72.0%**", "**77.3%**"]],
  [2.6, 0.8, 0.9, 0.9, 1, 1.1, 0.8]);
FIG("finetune.png", "Accuracy on the test comments before and after the emoji fix and fine-tuning", 6.4);
TABLE("Per-class results of the improved system on the test comments",
  ["Class", "Precision", "Recall", "F1", "Gold comments"],
  [["positive", "0.905", "0.921", "0.913", "165"], ["neutral", "0.621", "0.462", "0.529", "39"], ["negative", "0.615", "0.842", "0.711", "19"]],
  [1.6, 1.2, 1.2, 1.2, 1.4]);
P("After deploying the improved pipeline, all 4,857 stored comments were analysed again and the stored labels of the test comments were scored once more: they reach the same **83.4%**, which confirms that the improvement holds in the running system and not only in the evaluation script. Over all comments, the number labelled neutral fell from 2,356 to 654.");
H3("5.8.4 Discussion");
BUL([
  "**Overall accuracy rose from 65.9% to 83.4%** on unseen comments: 7.6 points come from keeping emoji and 9.9 points from fine-tuning.",
  "**Romanized Amharic rose from 40% to 72%** and Amharic in Ge'ez script from 68% to 87%. Fine-tuning on real Ethiopian YouTube comments taught the model the spelling, vocabulary and style that the original Twitter training data lacked.",
  "**The test part is small.** With 25 Romanized Amharic comments, one comment changes the accuracy by 4 points; the 95% confidence interval of 72% is roughly 54–90%. The direction of the result is clear, the exact value is not.",
  "**English dropped slightly** (90.9% → 87.3%, two comments), because keeping capitals and emoji changes a few English predictions. The difference is within the uncertainty of a 55-comment sample.",
  "**Negative comments improved most** (F1 0.585 in the first run, 0.711 now), but **neutral remains the hardest class** (F1 0.53): they are rare in the data (17% and 9% of the test part) and often depend on sarcasm or political context.",
  "A larger labelled set, with more neutral and negative examples, would make the result more robust.",
]);

// =================================================================== CHAPTER 6
H1("Chapter 6: Testing");
H2("6.1 Introduction");
P("This chapter reports how the system was tested and the actual results obtained. All results below were produced by running the tests on the team's computer on 5 November 2026 against the implemented code; no result is assumed.");
H2("6.2 Test Environment");
TABLE("Test environment",
  ["Item", "Value"],
  [["Hardware", "Apple MacBook (ARM64)"], ["Operating system", "macOS"], ["Backend", "Python 3.12.16, FastAPI 0.162, Uvicorn 0.54"],
   ["Database", "PostgreSQL 17.9, database socialmediamonitoring"], ["Frontend", "Next.js 16.2 on Node.js 22"],
   ["Test frameworks", "pytest 9.2, Python unittest, curl"], ["E-mail", "Gmail SMTP over SSL (port 465)"],
   ["Data", "Live YouTube Data API v3: channel of an Ethiopian music label (Dataset 1) and two Ethiopian news/interview videos (Dataset 2)"]],
  [1.8, 5.2]);
H2("6.3 Features to be Tested and Not Tested");
H3("6.3.1 Features Tested");
BUL([
  "Registration, login, input validation and unauthorized-access protection",
  "Workspace isolation between users",
  "YouTube OAuth connection, workspace and source creation",
  "Video and comment ingestion, deduplication, cursors and retry logic",
  "Language detection (including Romanized Amharic), spam detection, sentiment classification, topic clustering",
  "Analysis worker, aggregation and dashboard display",
  "Data models, YouTube client behaviour and normalization (unit level)",
  "E-mail verification, password reset and change, session invalidation and real e-mail delivery",
  "Platform administrator access, account actions, safety rules and audit log",
  "Single video links as sources, live progress tracking, built-in summary and analysis continuation",
]);
H3("6.3.2 Features Not Tested");
BUL([
  "Internal behaviour of third-party services (YouTube, Google OAuth, Hugging Face hub)",
  "Training from scratch (only fine-tuning was performed; its evaluation is in Section 5.8)",
  "Load and stress testing beyond a few users and three sources",
  "Experimental image/vision modules",
  "Performance of the online deployment under many simultaneous users (the free hosting plans of Section 4.5 are not intended for load testing)",
  "Accuracy of aspect-level labels against human labels (only comment-level sentiment and language were labelled)",
]);
H2("6.4 Pass/Fail Criteria");
BUL([
  "A test case passes when the actual result equals the expected result, including the HTTP status code.",
  "The system is accepted when all critical functions (authentication, isolation, ingestion, analysis, dashboard) pass and any failing test is documented with its cause.",
]);
H2("6.5 Automated Test Results");
TABLE("Automated test results",
  ["Test suite", "Type", "Tests", "Passed", "Failed"],
  [
    ["test_auth_schemas.py", "Unit", "38", "38", "0"],
    ["test_builtin_summary.py (new)", "Unit", "8", "8", "0"],
    ["test_ingestion_models.py", "Unit", "59", "59", "0"],
    ["test_aspect_sentiment.py (new)", "Unit", "26", "26", "0"],
    ["test_language_detection.py (new)", "Unit", "38", "38", "0"],
    ["test_normalizer.py", "Unit", "63", "63", "0"],
    ["test_retry.py", "Unit", "27", "27", "0"],
    ["test_schemas.py", "Unit", "42", "42", "0"],
    ["test_session_revocation.py (new)", "Unit", "17", "17", "0"],
    ["test_source_progress.py (new)", "Unit", "5", "5", "0"],
    ["test_video_sources.py (new)", "Unit", "15", "15", "0"],
    ["test_workspace_schemas.py", "Unit", "46", "46", "0"],
    ["test_youtube_client.py", "Unit", "40", "40", "0"],
    ["test_post_pipeline.py", "Integration (mocked API and DB)", "9", "9", "0"],
    ["test_comment_pipeline.py", "Integration (mocked API and DB)", "11", "11", "0"],
    ["test_absa_pipeline.py", "Integration", "4", "3", "0 (1 skipped)"],
    ["test_finetuned_routing.py (new)", "Unit", "9", "9", "0"],
    ["test_api_contracts.py", "API contract", "39", "39", "0"],
    ["**Total**", "", "**496**", "**495**", "**0 (1 skipped)**"],
  ], [2.6, 2.2, 0.8, 0.8, 0.8]);
P("All tests pass. Three API contract tests had expected the API to start a one-off worker process directly; the current design lets the persistent analysis worker claim queued runs, so the tests were updated to check that a run is queued and no extra process is started (D-07). One integration test is skipped because it evaluates an early experimental aspect module that the current system no longer uses; the accuracy of the pipeline that is used is measured in Sections 5.7 and 5.8.");

H2("6.6 Functional Test Cases");
// TC-01 – TC-16 are collected into one table (same layout as TC-17 – TC-40).
const tcRows = [];
const TC = (id, feature, pre, steps, expected, actual, status) =>
  tcRows.push([id, `**${feature}.** ${steps} *(precondition: ${pre})*`, expected, actual, status]);
TC("TC-01", "Health check", "Backend running", "GET /health", "HTTP 200, status ok, db connected", "HTTP 200 {\"status\":\"ok\",\"db\":\"connected\"}", "Pass");
TC("TC-02", "Unauthorized access is blocked", "Not logged in", "GET /auth/me, GET /workspaces, GET /workspaces/{id}/dashboard", "HTTP 401 for each", "HTTP 401 \"You must be logged in to perform this action.\" for all three", "Pass");
TC("TC-03", "Password rules on registration", "Backend running", "POST /auth/register with password \"abc\"", "HTTP 422 with explanation", "HTTP 422 \"Password must be at least 8 characters.\"", "Pass");
TC("TC-04", "Login with wrong credentials", "Backend running", "POST /auth/login with unknown email", "HTTP 401", "HTTP 401 \"Invalid email or password.\"", "Pass");
TC("TC-05", "Malformed request", "Backend running", "POST /auth/register with invalid JSON", "HTTP 422", "HTTP 422", "Pass");
TC("TC-06", "Registration and first-run flow", "Frontend and backend running", "Sign up in the browser with a valid password", "Account created, user logged in, \"Connect your brand account\" shown", "Account created and logged in; connect screen displayed", "Pass");
TC("TC-07", "Connect YouTube account", "Google OAuth client configured; user is a test user", "Click Connect YouTube, choose account, allow access", "Channel stored, refresh token kept", "Channel @ahavarecords5426 connected with refresh token", "Pass");
TC("TC-08", "Workspace isolation", "Workspace owned by user A; second user B registered", "As user B: GET /workspaces, GET /workspaces/{A's id}, GET …/comments", "B sees an empty list; HTTP 403 for A's workspace", "Empty list; HTTP 403 \"You are not a member of this workspace.\" (temporary user deleted afterwards)", "Pass");
TC("TC-09", "Source creation", "Workspace created", "Create workspace with brand channel", "Source resolved to channel ID and active", "Source active, channel id UCmYf_blQF8c1cjCqyyQnv_w", "Pass");
TC("TC-10", "Ingestion", "Active source", "Click Run now", "Video and comments stored without errors", "1 video, 71 comments (68 threads + replies) stored; ingestion logs completed", "Pass");
TC("TC-11", "Analysis of all comments", "Comments stored; brand filter off", "Reset & reanalyze", "All comments analysed with language and sentiment", "71 of 71 analysed; run completed", "Pass");
TC("TC-12", "Romanized Amharic detection", "Unit tests and real comments", "Run test_language_detection.py; analyse real comments", "Romanized Amharic → am-latn; English stays en", "18/18 tests pass; 17 real comments am-latn; 10/10 English controls stayed en", "Pass");
TC("TC-13", "Sentiment smoke test", "Models downloaded", "python run_pipeline_test.py", "Clear English and Amharic examples classified correctly", "\"This product is absolutely amazing!\" → positive 0.99; Amharic \"ይህ በጣም ጥሩ ምርት ነው…\" → positive 0.99; \"Terrible experience…\" → negative 0.96", "Pass");
TC("TC-14", "English spam detection", "Pipeline loaded", "Analyse \"Buy Bitcoin now! FREE MONEY click here http://…\"", "Flagged as spam", "is_spam = true, score 1.0", "Pass");
TC("TC-15", "Amharic spam detection", "Pipeline loaded", "Analyse \"እዚህ ጠቅ ያድርጉ እና ነፃ ገንዘብ ያግኙ http://…\"", "Flagged as spam", "is_spam = false, score 0.3 — one Amharic keyword matched; threshold not reached", "Fail (defect D-06)");
TC("TC-16", "Dashboard display", "Comments analysed", "Open Dashboard and Comment Intelligence", "Counts, sentiment mix, sources and example comments shown readably", "Values displayed; low-contrast text found and fixed (D-04); re-checked readable", "Pass after fix");
TABLE("Test cases TC-01 – TC-16: core functions on the first real data",
  ["ID", "Feature and steps", "Expected", "Actual result", "Status"], tcRows, [0.6, 2.2, 1.5, 2.7, 0.9]);
P("The features added later were tested in the same way against the running system, with temporary accounts and workspaces that were deleted afterwards. Their results are summarized in one table.");
TABLE("Test cases TC-17 – TC-32: account security, administration, video sources and progress",
  ["ID", "Feature and steps", "Expected", "Actual result", "Status"],
  [
    ["TC-17", "E-mail verification: open the link from the e-mail; open it again", "Account verified; reuse refused", "302 → /verify-email?success=true; is_verified false → true; second use → error=invalid_token", "Pass"],
    ["TC-18", "Real e-mail delivery through Gmail SMTP", "Verification e-mail arrives", "First attempt failed (port 587 timed out, certificate error, D-10); after the fix a test e-mail was sent without error and the team confirmed that verification and reset e-mails arrive", "Pass after fix"],
    ["TC-19", "Forgot password with an unknown and a real e-mail", "Identical replies", "Both: \"If an account with that email exists, you'll receive a reset link shortly.\"", "Pass"],
    ["TC-20", "Reset password with the e-mailed token; reuse it; use a bogus token; log in", "Reset once; old password refused; old sessions signed out", "Reset 200; reuse 400; bogus 400; old password 401; new password 200; old session 401", "Pass"],
    ["TC-21", "Change password: wrong current, same as old, weak, valid; check both devices", "401, 400, 422, 200; other device signed out", "401, 400, 422, 200; device A /auth/me 200, device B 401", "Pass"],
    ["TC-22", "Admin access: normal user and administrator call /admin/overview", "403 for user, 200 for admin", "403 and 200; /auth/me shows is_admin true for the administrator", "Pass"],
    ["TC-23", "Admin safety rules: act on own account; delete another administrator", "Refused", "Self-deactivate, self-demote, self-delete → 400; delete an administrator → 400", "Pass"],
    ["TC-24", "Deactivate a user, then reactivate", "Signed out and blocked; works again after reactivation", "/auth/me 401, login 401, re-register same e-mail 409; after reactivation login 200", "Pass"],
    ["TC-25", "Delete a user who owns a workspace and added a source to another workspace", "Owned data removed; shared source kept", "Owned workspace and its source removed; shared source kept with added_by empty (first attempt failed, D-09)", "Pass after fix"],
    ["TC-26", "Audit log after TC-22 – TC-25", "Every action listed", "7 actions listed with administrator, target and time", "Pass"],
    ["TC-27", "Add a youtu.be video link", "Video source; comments collected cheaply", "type video, 1 video, 1000 comments limit; 71 comments collected with 2 quota units; analysis started", "Pass"],
    ["TC-28", "Same video in another link form; non-existent video; channel link", "409; error with reason; channel source", "409 \"already a source\"; error \"Video not found…\"; channel source with 5 videos × 50 comments", "Pass"],
    ["TC-29", "Progress: add a video and watch the stages; press Run now twice", "Stages shown in order; second click refused", "validating → collecting → analysing 0% → 70% → done 100% in 58 s; second click 409 \"already running\"", "Pass"],
    ["TC-30", "Analysis continuation on the 152-comment video", "All comments analysed by the models", "Before the fix 50 of 152; after the fix 152 of 152 within 70 s (D-12)", "Pass after fix"],
    ["TC-31", "Built-in summary for a source with 152 comments and one with 0", "Paragraph; \"not enough\" message", "Five-sentence summary with percentages, ratio, aspects, languages and spam; \"Not enough analysed comments…\" for the empty source", "Pass"],
    ["TC-32", "Comment page summary counts with 152 comments", "Counts over all matching comments", "Before the fix only the 20 on screen were counted (D-13); after the fix 152 with percentages", "Pass after fix"],
    ["TC-33", "Mixed comment, real models: \"The voice is amazing but the video quality is bad\" and the same sentence in Amharic", "voice positive, video quality negative", "voice positive, video quality negative in both languages", "Pass"],
    ["TC-34", "Aspects on 449 real comments after re-analysis", "Aspects found; no false price mentions", "Before: 0 aspect mentions, then 16 false price mentions (D-19, D-20); after: song/music, voice, message, content, presenter found; price 0", "Pass after fix"],
    ["TC-35", "Language detection on the 4,857 stored comments", "Fewer unrelated languages", "am-latn 68 → 176, om 0 → 84, unrelated 1,027 → 511; same result on every run", "Pass"],
    ["TC-36", "Log in on two devices, log out device B, reuse a copy of B's cookie", "Copied cookie rejected; device A still signed in", "Copied cookie 401; device A 200; both devices listed before logout", "Pass"],
    ["TC-37", "POST from another website (Origin https://evil.example)", "Rejected; session unaffected", "403 \"Request blocked\"; /auth/me still 200", "Pass"],
    ["TC-38", "Six wrong passwords, then the correct one", "Lockout", "401 five times, then 429; correct password refused during the lockout", "Pass"],
    ["TC-39", "Real pipeline with the fine-tuned model: ❤❤❤; Betam des ylale brtu; Eduya gata yimesgen; Jabaadhu goota keenya; Koshasha banda nesh", "positive, positive, positive, positive, negative", "The first four positive as expected (before fine-tuning the first three were neutral); *Koshasha banda nesh* was labelled positive with low confidence (0.52) by the final model instead of negative", "Pass for 4 of 5"],
    ["TC-40", "Remove the fine-tuned model folder", "System falls back to the original model", "Original model loaded; warning logged (unit test)", "Pass"],
  ], [0.6, 2.2, 1.5, 2.7, 0.9]);

H2("6.7 Defects Found");
TABLE("Defect log",
  ["ID", "Description", "Severity", "Status"],
  [
    ["D-01", "Brand filter marked all comments neutral without analysis", "High", "Fixed (configurable setting)"],
    ["D-02", "Amharic model load failure hidden; Amharic comments became neutral", "High", "Fixed (error logging); model now loads"],
    ["D-03", "Romanized Amharic misidentified as unrelated languages", "Medium", "Fixed (am-latn detection)"],
    ["D-04", "Low text contrast in dashboard, badges and alerts", "Medium", "Fixed"],
    ["D-05", "Old product name shown in the interface", "Low", "Fixed"],
    ["D-06", "Amharic spam not detected (only one Amharic spam phrase in keyword list)", "Medium", "Open – extend Amharic spam keywords"],
    ["D-07", "Three API contract tests outdated after worker redesign", "Low", "Fixed (tests updated)"],
    ["D-08", "Duplicate route definitions for the summary endpoints", "Low", "Fixed (duplicates removed)"],
    ["D-09", "Deleting a user failed: sources.added_by was NOT NULL but set to NULL on delete", "Medium", "Fixed (migration 017)"],
    ["D-10", "E-mails never sent: settings not read from .env, port 587 blocked, missing certificate file", "High", "Fixed (settings, port 465, certifi)"],
    ["D-11", "Verification, reset and change-password existed in the API but had no pages", "High", "Fixed (new pages)"],
    ["D-12", "Analysis stopped after 50 comments per collection when the scheduler was off", "High", "Fixed (follow-up runs)"],
    ["D-13", "Comment page \"AI summary\" counted only the comments on the current page", "Medium", "Fixed (totals; renamed Summary)"],
    ["D-14", "Analytics AI summary always failed without an external AI key and hid the error", "Medium", "Fixed (built-in summary; errors shown)"],
    ["D-15", "Header always showed \"Live ingest: Active\"; no progress after Run now", "Medium", "Fixed (progress tracking)"],
    ["D-16", "Frontend development server used ~870% CPU because a stray lockfile made it watch the whole home folder", "Medium", "Fixed (turbopack.root set)"],
    ["D-17", "Tigrinya comments treated as Amharic", "Medium", "Open – future work"],
    ["D-18", "Emoji-only comments always labelled neutral (114 of 115; annotators: 84 positive): the cleaning step deleted emoji before sentiment analysis", "High", "Fixed (emoji kept for the models; Section 5.8)"],
    ["D-19", "Default aspects never matched any comment; every aspect copied the overall sentiment", "High", "Fixed (aspect lexicon, clause-level sentiment)"],
    ["D-20", "Amharic aspect keywords matched inside other words (16 false price mentions)", "Medium", "Fixed (word-start matching)"],
    ["D-21", "About half of Romanized Amharic and all Afaan Oromo reported as unrelated languages; results changed between runs", "Medium", "Fixed (extended detection, fixed seed)"],
    ["D-22", "Logout did not end the session on the server; no protection against password guessing or cross-site requests", "High", "Fixed (server-side sessions, lockout, Origin check)"],
  ], [0.6, 3.9, 0.9, 1.6]);

H2("6.8 Usability Acceptance Test (Form)");
P("A usability session is planned with three to five representative users (for example, communication staff of a media house or bank). Each participant performs the tasks below without help while a team member observes. The form will be completed with the real observations and attached to the final submission.");
TABLE("Usability test tasks (to be completed during the session)",
  ["Task", "Description", "Completed (Y/N)", "Time", "Observations"],
  [
    ["T1", "Sign up and log in", "", "", ""],
    ["T2", "Connect a YouTube account", "", "", ""],
    ["T3", "Create a workspace with two aspects", "", "", ""],
    ["T4", "Add a channel and run ingestion", "", "", ""],
    ["T5", "Find the most negative comment of the week", "", "", ""],
    ["T6", "Find which aspect has the most negative comments", "", "", ""],
    ["T7", "Switch the interface to Amharic", "", "", ""],
    ["T8", "Acknowledge and resolve an alert", "", "", ""],
    ["T9", "Reset a forgotten password by e-mail", "", "", ""],
    ["T10", "Add a single video link and wait until the progress bar shows 100%", "", "", ""],
  ], [0.6, 2.8, 1.1, 0.8, 1.7]);
TABLE("Usability rating (1 = poor, 5 = excellent)",
  ["Criterion", "Rating", "Remarks"],
  [["Ease of use", "", ""], ["Navigation", "", ""], ["Readability", "", ""], ["Usefulness of results", "", ""], ["Amharic support", "", ""], ["Overall satisfaction", "", ""]],
  [2.6, 1, 3.4]);

// =================================================================== CHAPTER 7
H1("Chapter 7: Conclusion, Limitations and Future Work");
H2("7.1 Conclusion");
P("This project designed and implemented the Social Media Monitoring and Comment Intelligence system, a web-based platform that collects public YouTube comments, analyses Amharic and English text with pretrained deep learning models, organizes the results by sentiment, aspect and topic, and alerts users when opinion turns negative or spam rises. The system was installed and run end to end on real Ethiopian data, passed all 495 automated tests (1 test of an unused experimental pipeline is skipped), and passed the functional test cases except one documented spam-detection weakness.");
P("Beyond integration, the team identified and fixed real problems through measurement: an always-on brand filter that prevented analysis, a silently failing Amharic model, and the misidentification of Romanized Amharic. The new Romanized Amharic detection step raised the number of comments routed to the Amharic model from 17 to 34 on the test channel and is a concrete contribution toward Ethiopian-language social media analysis.");
P("The system was then completed for real use: e-mail verification and password recovery with real e-mail delivery, sign-out of other devices after a password change, a platform administrator with an audited admin dashboard, single video links as sources, live progress tracking and a built-in written summary. Testing these features found and fixed further real defects, most importantly an analysis run that stopped after 50 comments. A second evaluation on 368 comments from two news and interview videos confirmed the pipeline at a larger scale and showed where it still needs work: emoji-only comments, short Latin-script comments and Tigrinya.");
P("Finally, the system was evaluated against human judgement. 1,500 comments from nine sources were labelled by the three team members (agreement Fleiss' κ = 0.776). Against these labels the first version of the system reached 64.6% accuracy, with only 41.8% for Romanized Amharic. Two improvements followed from this measurement: emoji are no longer deleted before sentiment analysis, and the Amharic model was fine-tuned on the team's own labelled comments. On 223 unseen test comments, accuracy rose from **65.9% to 83.4%**, Romanized Amharic from **40% to 72%** and Amharic in Ge'ez script from **68% to 87%**; the language is detected correctly for 92.3% of comments. Aspect-level sentiment now scores each aspect on its own clause, and sessions are managed on the server with idle timeout, device sign-out and protection against password guessing and cross-site requests.");
P("The system was finally deployed online at https://smmci.vercel.app on managed cloud services (Vercel, Render and Neon, with Brevo for e-mail), while the analysis worker with the fine-tuned model runs on a team computer that shares the online database. For public use, new accounts must choose a password that passes a strength policy and accept the published Terms of Service and Privacy Policy; connecting a YouTube account became optional, because public comments are collected with the system's own API key; and the interface offers a light and a dark theme.");
H2("7.2 Limitations");
BUL([
  "Only the Amharic model was fine-tuned, on 1,029 comments; the test part is small (223 comments, 25 in Romanized Amharic), so the reported accuracies are uncertain by several points.",
  "Aspects are matched by a keyword lexicon; aspects that are only implied are not found, and about 80% of comments fall under general opinion.",
  "Only YouTube is supported, and only text is analysed in the evaluated pipeline.",
  "Neutral and negative comments are still recognised less well than positive ones (test F1 0.53 and 0.71).",
  "The evaluation covers 1,500 labelled comments from nine sources; aspect-level labels were not evaluated against human labels.",
  "Tigrinya is treated as Amharic.",
  "Summaries are rule-based: reliable and reproducible, but less fluent than text written by a person.",
  "The online deployment runs on free plans: services pause when idle, and new comments are analysed only while the team computer that runs the analysis worker is switched on. Password-reset and verification e-mails are not yet rate-limited.",
  "The Google sign-in used to connect a YouTube account has not been verified by Google, so users who connect an account see an \"unverified app\" warning; connecting is optional.",
]);
H2("7.3 Challenges Encountered");
BUL([
  "**Time and compute for training.** Training models for Ethiopian languages from scratch requires very large labelled datasets and many hours of GPU time, which were not available. Fine-tuning only the top layers of an existing model on our own 1,029 labelled comments was feasible on a laptop in minutes and gave most of the benefit.",
  "**Labelled data.** There is little publicly available labelled Ethiopian social-media data, especially for Romanized Amharic and for languages such as Afaan Oromo and Tigrinya.",
  "**Large models on a laptop.** The models require about 3 GB of downloads and several gigabytes of memory; a failed download caused a silent error that took investigation to find.",
  "**External access set-up.** Google Cloud project, YouTube API key, OAuth consent screen and test users had to be configured correctly before data could be collected.",
  "**Network restrictions.** The local network blocked the usual e-mail port (587), so e-mail had to be sent over SSL on port 465.",
  "**Free hosting limits.** Free cloud plans offer about 0.5 GB of memory, far less than the 3–4 GB the fine-tuned model needs. Because the analysis worker was already a separate process that communicates only through the database, it could run on a team computer while the website, API and database run in the cloud.",
  "**Invisible background work.** Collection and analysis run in the background; without progress tracking it was impossible to tell whether they were running, finished or stuck, which hid the 50-comment analysis defect.",
]);
H2("7.4 Future Work");
P("The future work below is not a general wish list: each item comes from something the team observed while building, testing and measuring the system. The measurements of Chapters 5 and 6 showed what already works, where the remaining errors are, and which improvements give the most benefit for the effort; Table " + (tables.length + 1) + " links every item to that evidence.");
TABLE("Future work and the evidence from this project that motivates it",
  ["Future work", "What motivated it (evidence from this project)", "Expected benefit"],
  [
    ["1. More labelled data (next step)", "Fine-tuning on only 1,029 labelled comments raised test accuracy by about 10 points; the test part has only 25 Romanized Amharic comments (95% interval about 54–90%); neutral and negative remain weak (F1 0.51 and 0.59)", "Higher accuracy where it is lowest, and a precise, defensible accuracy estimate"],
    ["2. Fine-tuned models for Afaan Oromo and Tigrinya", "84 Afaan Oromo comments were found and are detected correctly only 61% of the time; Tigrinya comments are treated as Amharic (D-17); Ethiopian music audiences comment in several languages", "Correct language and sentiment for more of Ethiopia's audiences"],
    ["3. Transliteration of Romanized Amharic", "Romanized Amharic was the weakest group (40% before, 72% after fine-tuning) because the Amharic model was trained mainly on Ge'ez script", "The model receives the script it knows best, without more labelling"],
    ["4. Learned aspect extraction", "About 80% of comments fall under general opinion; implied aspects are missed; keyword matching produced false matches such as ብር inside ገብርኤል (D-20)", "Richer aspect results with fewer manual keyword lists"],
    ["5. Multimodal analysis", "Many comments react to what is seen in the video (clothes, the clip, the house tour), which text alone cannot interpret", "Comments understood together with the video they refer to"],
    ["6. More platforms", "Ethiopian audiences are also very active on Facebook, Telegram and TikTok; the analysis, alerts and dashboard do not depend on YouTube, only the collector does, but these platforms require approved API access", "Monitoring across the platforms organizations actually use"],
    ["7. Toxicity and hate-speech detection", "Labelling revealed insults, ethnic and religious attacks and political abuse that a positive/neutral/negative label does not separate from ordinary criticism", "Dedicated alerts for harmful content, not only for negative opinion"],
    ["8. Better Amharic spam detection", "Amharic spam is not detected (D-06); a repeated slogan was posted many times under one video and had to be skipped by the annotators", "Cleaner statistics and fewer false alerts"],
    ["9. Smaller measured improvements", "Short Latin-script comments are still sometimes reported as unrelated languages; Amharic has several spellings of the same sound (ሀ/ሐ/ኀ, ጸ/ፀ)", "Small accuracy gains, each verified on the labelled set"],
    ["10. Always-on analysis worker", "The system is online, but the free API server has 512 MB of memory while the model needs 3–4 GB, so the worker runs on a team computer; reset and verification e-mails are not yet rate-limited", "Analysis around the clock without a team computer, and real use by an organization"],
  ], [1.9, 3.3, 1.8]);
P("The most important lesson behind this list is that **measurement guided every improvement**: the emoji defect and the weakness of Romanized Amharic were invisible until the system was compared with human labels. Future work should therefore keep the same cycle — label, measure, improve, measure again — using the scripts already in the project (score_labels.py, finetune_sentiment.py and evaluate_sentiment.py).");
H2("7.5 Recommendations");
BUL([
  "Organizations adopting the system should keep the brand filter off for full audience understanding, and use brand aliases only when monitoring mentions on other channels.",
  "Results for Romanized Amharic and for negative comments should still be interpreted with care; re-run the evaluation (scripts/score_labels.py --current) after any model change.",
  "Future teams should start data annotation early, because labelled data is the main bottleneck for Ethiopian-language models.",
  "Use only comments whose source shows 100% analysed when exporting data for evaluation; earlier labels may still be temporary keyword labels.",
  "Use single video links to build focused datasets cheaply, and keep channel sources for continuous monitoring.",
]);

// =================================================================== REFERENCES
H1("References");
[
  "B. Liu, *Sentiment Analysis and Opinion Mining*. San Rafael, CA: Morgan & Claypool, 2012.",
  "C. J. Hutto and E. Gilbert, \"VADER: A parsimonious rule-based model for sentiment analysis of social media text,\" in *Proc. 8th Int. AAAI Conf. Weblogs and Social Media (ICWSM)*, 2014.",
  "A. Vaswani *et al.*, \"Attention is all you need,\" in *Advances in Neural Information Processing Systems 30 (NeurIPS)*, 2017.",
  "J. Devlin, M.-W. Chang, K. Lee and K. Toutanova, \"BERT: Pre-training of deep bidirectional transformers for language understanding,\" in *Proc. NAACL-HLT*, 2019, pp. 4171–4186.",
  "Y. Liu *et al.*, \"RoBERTa: A robustly optimized BERT pretraining approach,\" arXiv:1907.11692, 2019.",
  "T. Wolf *et al.*, \"Transformers: State-of-the-art natural language processing,\" in *Proc. EMNLP 2020: System Demonstrations*, 2020, pp. 38–45.",
  "F. Barbieri, J. Camacho-Collados, L. Espinosa-Anke and L. Neves, \"TweetEval: Unified benchmark and comparative evaluation for tweet classification,\" in *Findings of EMNLP*, 2020.",
  "D. Loureiro, F. Barbieri, L. Neves, L. Espinosa-Anke and J. Camacho-Collados, \"TimeLMs: Diachronic language models from Twitter,\" in *Proc. ACL: System Demonstrations*, 2022.",
  "A. Conneau *et al.*, \"Unsupervised cross-lingual representation learning at scale,\" in *Proc. ACL*, 2020, pp. 8440–8451.",
  "J. O. Alabi, D. I. Adelani, M. Mosbach and D. Klakow, \"Adapting pre-trained language models to African languages via multilingual adaptive fine-tuning,\" in *Proc. COLING*, 2022, pp. 4336–4349.",
  "S. H. Muhammad *et al.*, \"AfriSenti: A Twitter sentiment analysis benchmark for African languages,\" in *Proc. EMNLP*, 2023.",
  "M. Pontiki *et al.*, \"SemEval-2014 Task 4: Aspect based sentiment analysis,\" in *Proc. 8th Int. Workshop on Semantic Evaluation (SemEval)*, 2014, pp. 27–35.",
  "G. Salton and C. Buckley, \"Term-weighting approaches in automatic text retrieval,\" *Information Processing & Management*, vol. 24, no. 5, pp. 513–523, 1988.",
  "J. MacQueen, \"Some methods for classification and analysis of multivariate observations,\" in *Proc. 5th Berkeley Symp. Mathematical Statistics and Probability*, 1967, pp. 281–297.",
  "N. Shuyo, \"Language detection library for Java,\" 2010. [Online]. Available: https://github.com/shuyo/language-detection",
  "Federal Democratic Republic of Ethiopia, *Personal Data Protection Proclamation No. 1321/2024*, Federal Negarit Gazette, 2024.",
  "Google, \"YouTube Data API v3 reference,\" [Online]. Available: https://developers.google.com/youtube/v3",
  "Hugging Face, \"cardiffnlp/twitter-roberta-base-sentiment-latest\" and \"Davlan/afrisenti-twitter-sentiment-afroxlmr-large\" model cards, [Online]. Available: https://huggingface.co",
  "FastAPI documentation, [Online]. Available: https://fastapi.tiangolo.com",
  "PostgreSQL Global Development Group, \"PostgreSQL 17 documentation,\" [Online]. Available: https://www.postgresql.org/docs/17/",
  "Vercel, \"Next.js documentation,\" [Online]. Available: https://nextjs.org/docs",
  "P. A. Grassi *et al.*, \"Digital identity guidelines: Authentication and lifecycle management,\" National Institute of Standards and Technology, Gaithersburg, MD, NIST Special Publication 800-63B, Jun. 2017.",
  "Google, \"Google API Services User Data Policy,\" [Online]. Available: https://developers.google.com/terms/api-services-user-data-policy",
  "Render, \"Render documentation,\" [Online]. Available: https://render.com/docs",
  "Neon, \"Neon documentation,\" [Online]. Available: https://neon.com/docs",
  "Brevo, \"Brevo API reference: transactional e-mails,\" [Online]. Available: https://developers.brevo.com",
  "HiLCoE School of Computer Science and Technology, *Senior Project Documentation Guideline*, Version 1.4.3, 2024.",
].forEach((r, i) => body.push(new Paragraph({
  children: [new TextRun({ text: `[${i + 1}] ` }), ...runs(r)], spacing: { after: 100 }, indent: { left: 567, hanging: 567 },
})));

// =================================================================== ANNEXES
H1("Annexes");
H2("Annex A: User Manual");
H3("A.1 Installation for development (administrator)");
NUM([
  "Install Python 3.12, Node.js 20 or later and PostgreSQL 14 or later (Postgres.app on macOS).",
  "Create a database, for example `createdb socialmediamonitoring`, or in pgAdmin: right-click Databases → Create → Database, and on the Definition tab choose template0.",
  "In the project folder run `python3.12 -m venv venv`, `source venv/bin/activate` and `pip install -r requirements.txt`.",
  "Copy `.env.example` to `.env` and set DATABASE_URL, SESSION_SECRET_KEY, YOUTUBE_API_KEY, GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET and GOOGLE_REDIRECT_URI (Annex D). For real e-mail set EMAIL_PROVIDER=smtp and the SMTP settings (a Gmail app password, port 465); set ADMIN_EMAILS to the e-mail of the first administrator.",
  "Create the tables with `python -m app.db.migrate`.",
  "Start the backend with `uvicorn app.main:app --reload --port 5000` and check http://localhost:5000/health.",
  "In a second terminal run `cd frontend`, `npm install` and `npm run dev`, then open http://localhost:3000.",
]);
P("On macOS, if port 5000 is already in use, turn off *AirPlay Receiver* in System Settings → General → AirDrop & Handoff.");
H3("A.2 Online deployment (summary)");
P("The steps below reproduce the online deployment of Section 4.5. Secret values are entered only in the dashboards of the hosting services, never in the code repository.");
NUM([
  "**Code and model:** publish the project to a private GitHub repository (the `models/` folder is excluded) and upload the fine-tuned model to a private Hugging Face Hub repository.",
  "**Database (Neon):** create a project with PostgreSQL 17, copy the *direct* connection string, and import the data with `pg_dump` and `psql` (or start empty; the tables are created automatically).",
  "**API (Render):** choose New → Blueprint and select the repository. Render reads `render.yaml`, installs `deploy/requirements-api.txt` and starts `deploy/render-start.sh`, which applies the migrations and starts Uvicorn. Under Environment, add the variables of Annex D (DATABASE_URL, a new 64-character SESSION_SECRET_KEY, APP_URL, FRONTEND_URL, the Google and YouTube keys, EMAIL_PROVIDER=brevo, BREVO_API_KEY, EMAIL_FROM, ADMIN_EMAILS) and check `https://<api>.onrender.com/health`.",
  "**Web application (Vercel):** choose Add New → Project, import the repository, set Root Directory to `frontend` and the variable BACKEND_URL to the Render address, and deploy. Always use the production address (for example https://smmci.vercel.app).",
  "**E-mail (Brevo):** add and confirm a sender address, create an API key with only the *Transactional emails* permission, and turn off IP blocking if it is enabled.",
  "**Google:** add `https://<website>/api/auth/youtube/callback` as an authorised redirect URI, and in Google Auth Platform → Branding enter the home page, `/privacy` and `/terms` addresses.",
  "**Analysis worker:** on a computer with the model and at least 8 GB of memory, run `sh deploy/run-worker-online.sh`; it connects to the online database and analyses every queued run.",
]);
H3("A.3 Obtaining Google credentials");
NUM([
  "In Google Cloud Console create a project and enable **YouTube Data API v3** (APIs & Services → Library).",
  "Create an **API key** (APIs & Services → Credentials → Create credentials → API key) restricted to YouTube Data API v3.",
  "In **Google Auth Platform**, complete the set-up (External audience), add your Gmail under Audience → Test users, and add the `youtube.readonly` scope under Data Access.",
  "Under Clients, create a **Web application** client with redirect URI `http://localhost:5000/auth/youtube/callback` for development (online: `https://smmci.vercel.app/api/auth/youtube/callback`) and copy the client ID and secret.",
]);
H3("A.4 Using the system");
NUM([
  "**Open** https://smmci.vercel.app (or http://localhost:3000 on a development computer). If the first page takes a while to load, the online services are waking up after a pause.",
  "**Sign up** with your name, e-mail and a password. The checklist under the field shows which rules are met and a bar shows the strength; use a longer password made of a few unrelated words. Tick *I have read and agree to the Terms of Service and the Privacy Policy* (both open from the links) and click Create Account.",
  "**Connect YouTube (optional):** click Connect YouTube and allow read-only access, or click *Skip for now* — any public video or channel can be monitored without it, and the account can be connected later in Settings. If Google warns that the app is unverified, choose Advanced → Go to the app.",
  "**Create a workspace:** enter a name, choose the brand channel, and optionally add brand aliases and aspects.",
  "**Sources:** your channel is added automatically. To add another, click Add source and paste a channel URL, or paste a single video link (youtube.com/watch?v=…, youtu.be/…, /shorts/…) to analyse just that video. Use Edit limits to change videos per run and comments per video.",
  "**Collect comments:** click Run now on a source (a video link starts by itself). The progress bar shows Collect → Analyse → Done; wait until it shows 100%. The indicator at the top of every page shows the same status.",
  "**View results:** Dashboard (overview), Comment Intelligence (individual comments), Analytics (trends, aspects, topics) and Alerts.",
  "**Settings:** manage brand aliases, aspects, alert thresholds and members. Use the language switch to change between English and Amharic, and the sun/moon button to change between the light and the dark theme.",
  "**Account:** verify your e-mail with the link sent at sign-up (or Resend on the yellow banner). On the Profile page you can change your password. If you forget it, click *Forgot password?* on the login page.",
  "**Administration (administrators only):** open Admin in the sidebar to see system totals, YouTube quota used today and recent failures, to manage accounts (verify, send reset link, deactivate, reactivate, grant or remove admin, delete) and to read the audit log.",
]);
H3("A.5 Error handling and help");
TABLE("Common messages and solutions",
  ["Message or symptom", "Cause", "Solution"],
  [
    ["\"Password is too common or easy to guess\" or another password rule", "The new password does not satisfy the password policy", "Follow the checklist under the field; use a longer password of unrelated words that does not contain your name or e-mail"],
    ["\"Please accept the Terms of Service and Privacy Policy…\"", "Agreement box not ticked", "Read the two documents and tick the box"],
    ["\"The server took too long to respond…\"", "The online services were paused and are waking up", "Wait a moment and try again"],
    ["\"Invalid email or password\"", "Wrong credentials", "Check e-mail and password"],
    ["Error 400: redirect_uri_mismatch", "Redirect URI differs from Google client", "Register exactly http://localhost:5000/auth/youtube/callback (local) or https://smmci.vercel.app/api/auth/youtube/callback (online)"],
    ["Error 403: access_denied", "Gmail not added as test user", "Add it under Google Auth Platform → Audience → Test users"],
    ["Returned with no_youtube_channel", "Google account has no channel", "Create a YouTube channel and connect again"],
    ["\"You are not a member of this workspace\"", "Opening another organization's workspace", "Ask the owner to invite you"],
    ["Most comments neutral", "Brand filter on, or models still downloading", "Set ANALYSIS_REQUIRE_BRAND_MENTION=false; wait for the first model download; reanalyse"],
    ["quotaExceeded during collection", "Daily YouTube quota used", "Collection resumes automatically after the quota resets"],
    ["Verification or reset e-mail not received", "E-mail provider not configured, or the message was filtered", "Online: check EMAIL_PROVIDER=brevo and BREVO_API_KEY; locally: EMAIL_PROVIDER=smtp with a Gmail app password and port 465; check the spam folder"],
    ["\"This source is already running\"", "Run now pressed while the source is collecting", "Wait for the progress bar to finish"],
    ["Progress shows \"The run stopped unexpectedly\"", "Server restarted during a run", "Press Run now again"],
    ["\"Administrator access is required\"", "Non-administrator opened the admin page", "Ask an administrator for access"],
  ], [2.2, 2.2, 2.6]);
H2("Annex B: Data Collection Tool");
P("Data is collected exclusively through the official YouTube Data API v3 using an API key and, for account connection, OAuth 2.0 with read-only scope. Only public videos and comments are collected.");
TABLE("YouTube Data API operations used and their quota cost",
  ["Operation", "Purpose", "Quota cost"],
  [["search.list", "List a channel's videos (newest or most viewed)", "100 units per call"], ["videos.list", "Video details and statistics (up to 50 per call); resolving a single video link", "1 unit per call"],
   ["commentThreads.list", "Comments and replies (up to 100 per page)", "1 unit per call"], ["channels.list", "Resolve and describe a channel", "1 unit per call"]],
  [1.8, 3.6, 1.6]);
H2("Annex C: Milestone Report Template");
TABLE("Milestone report",
  ["Field", "Entry"],
  [["Project title", "Social Media Monitoring and Comment Intelligence: Aspect-Based Sentiment Analysis and Alerting for Amharic and English YouTube Content"],
   ["Team members", "Enku Girma (DO4367), Huda Salhadin (RI9753), Abel Dereje (GZ5464)"], ["Advisor", "Dr. Hassen R."],
   ["Report number", ""], ["Date", ""], ["Tasks accomplished", ""], ["Next tasks", ""], ["Issues / risks", ""], ["Signatures", ""]],
  [1.8, 5.2]);
H2("Annex D: Configuration Settings");
TABLE("Main environment variables (.env)",
  ["Variable", "Meaning", "Example / default"],
  [
    ["DATABASE_URL", "PostgreSQL connection", "postgresql://user@localhost:5432/socialmediamonitoring"],
    ["SESSION_SECRET_KEY", "Secret for signing session cookies", "64 random hexadecimal characters"],
    ["YOUTUBE_API_KEY", "YouTube Data API key", "AIza…"],
    ["GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET", "OAuth client", "…apps.googleusercontent.com / GOCSPX-…"],
    ["GOOGLE_REDIRECT_URI", "OAuth callback", "http://localhost:5000/auth/youtube/callback; online https://smmci.vercel.app/api/auth/youtube/callback"],
    ["SCHEDULER_ENABLED", "Run scheduled ingestion", "false"],
    ["ANALYSIS_AUTO_RUN_ENABLED", "Start the analysis worker with the API", "true"],
    ["ANALYSIS_REQUIRE_BRAND_MENTION", "Analyse only brand-mentioning comments", "true (set false for research)"],
    ["ANALYSIS_WORKER_BATCH_SIZE", "Comments per batch", "10"],
    ["ENV", "development or production (production makes cookies secure-only)", "development"],
    ["APP_URL / FRONTEND_URL", "Public addresses of the API and the web application", "https://… in production"],
    ["EMAIL_PROVIDER", "console (print), smtp, brevo or resend", "brevo (online), smtp (local)"],
    ["BREVO_API_KEY", "Brevo API key with the Transactional emails permission", "xkeysib-…"],
    ["SMTP_HOST / SMTP_PORT", "Mail server", "smtp.gmail.com / 465"],
    ["SMTP_USERNAME / SMTP_PASSWORD", "Sending account and its app password", "name@gmail.com / 16-character app password"],
    ["EMAIL_FROM", "Sender shown in e-mails", "Social Media Monitoring <name@gmail.com>"],
    ["ADMIN_EMAILS", "E-mails that become platform administrators", "comma-separated e-mails"],
    ["REQUIRE_EMAIL_VERIFICATION", "Block YouTube connection until the e-mail is verified", "false"],
    ["SESSION_IDLE_MINUTES / SESSION_ABSOLUTE_HOURS", "Session ends after this inactivity / at the latest after", "120 / 168"],
    ["LOGIN_MAX_FAILURES / LOGIN_LOCKOUT_MINUTES", "Wrong passwords before lockout / lockout window", "5 / 15"],
    ["ANALYSIS_ASPECT_CLAUSE_LEVEL", "Score each aspect on its own clause (false: whole comment)", "true"],
    ["AMHARIC_SENTIMENT_MODEL", "Folder of the fine-tuned model or a Hugging Face model id", "models/afroxlmr-smmci"],
    ["SENTIMENT_NON_ENGLISH_TO_AMHARIC_MODEL", "Send every non-English comment to that model", "true"],
    ["BACKEND_URL (web application)", "Address of the API that /api requests are forwarded to", "https://smmci-api.onrender.com"],
  ], [2.6, 2.3, 2.1]);

H2("Annex E: Labelling Guideline (summary)");
TABLE("Rules given to the annotators",
  ["Case", "Label"],
  [["Praise, love, thanks, support, blessing, prayer for the person (ተባረክ, የኔ ጀግና, betam konjo, God bless you)", "positive"],
   ["Criticism, insult, anger, complaint, mockery (ውሸታም, boring, banda)", "negative"],
   ["Question, fact, timestamp, greeting or name without opinion (መፅሐፉን የት ላግኘው?, 1:27)", "neutral"],
   ["Mixed feelings", "the dominant part, usually after but / ግን; neutral if balanced"],
   ["Condolence with support (ነፍስ ይማር, RIP bro)", "positive"],
   ["Sarcasm", "the intended meaning"],
   ["Emoji only: ❤ 🙏 🔥 👏 😍 / 😡 👎 🤮 / 😂 alone or unclear", "positive / negative / neutral"],
   ["Unreadable, unknown language, spam or advertising", "skip"],
   ["Language: am, am-latn, en, om, ti, mixed, emoji-only, other; a name alone does not change the language", "language column"]],
  [4.6, 2.4]);
P("Before labelling, the annotators labelled the same first 20 comments, compared them and agreed on unclear rules; after that each annotator worked alone.");

// =================================================================== FRONT MATTER
const C = (text, size, opts = {}) => new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: opts.after ?? 120, before: opts.before ?? 0 },
  children: [new TextRun({ text, size, font: opts.font || "Calibri", bold: opts.bold, italics: opts.italics, allCaps: opts.caps })] });
const TITLE = "SOCIAL MEDIA MONITORING AND COMMENT INTELLIGENCE: ASPECT-BASED SENTIMENT ANALYSIS AND ALERTING FOR AMHARIC AND ENGLISH YOUTUBE CONTENT";
const MEMBERS = [["ENKU GIRMA", "DO4367"], ["HUDA SALHADIN", "RI9753"], ["ABEL DEREJE", "GZ5464"]];
const memberLines = () => MEMBERS.map(([n, id]) => C(`${n}  (${id})`, 32, { bold: true, after: 40 }));
const logo = fs.readFileSync(LOGO);
const pb = () => new Paragraph({ children: [new PageBreak()] });

const front = [
  // Annex A cover page
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { before: 600, after: 60 },
    children: [new ImageRun({ type: "png", data: logo, transformation: { width: 110, height: 110 } })] }),
  C("HiLCoE", 28, { font: "Cooper Black", after: 40 }),
  C("School of Computer Science and Technology", 32, { bold: true, after: 1200 }),
  C(TITLE, 32, { bold: true, after: 600 }),
  C("SENIOR PROJECT FINAL DOCUMENT", 32, { bold: true, after: 900 }),
  C("Prepared by:", 32, { bold: true, after: 120 }),
  ...memberLines(),
  C("DECEMBER 2026", 32, { bold: true, before: 1100 }),
  pb(),
  // Annex B title page
  C(TITLE, 32, { bold: true, before: 600, after: 1200 }),
  C("Prepared by:", 32, { bold: true, after: 120 }),
  ...memberLines(),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { before: 1000, after: 1000 }, children: [
    new TextRun({ text: "A SENIOR PROJECT DOCUMENT SUBMITTED TO THE UNDERGRADUATE PROGRAMME OFFICE IN PARTIAL FULFILLMENT OF THE REQUIREMENTS FOR THE DEGREE OF BACHELOR OF SCIENCE IN ", font: "Calibri", size: 32, bold: true }),
    new TextRun({ text: "SOFTWARE ENGINEERING", font: "Calibri", size: 32, bold: true }),
  ] }),
  C("Advisor:", 32, { bold: true, after: 120 }),
  C("DR. HASSEN R.", 32, { bold: true, after: 1000 }),
  C("DECEMBER 2026", 32, { bold: true }),
  pb(),
  // Annex C approval page
  C("HiLCoE", 28, { font: "Cooper Black", before: 400, after: 40 }),
  C("School of Computer Science and Technology", 32, { bold: true, after: 900 }),
  C("Social Media Monitoring and Comment Intelligence: Aspect-Based Sentiment Analysis and Alerting for Amharic and English YouTube Content", 32, { bold: true, after: 900 }),
  C("Prepared by:", 32, { bold: true, after: 120 }),
  ...memberLines(),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { before: 1000, after: 600 }, children: [new TextRun({ text: "Approved By:", font: "Calibri", size: 32, bold: true, underline: {} })] }),
  ...["Advisor:", "Examiner:"].flatMap((role) => [
    new Paragraph({ spacing: { before: 400, after: 0 }, tabStops: [{ type: "left", position: 4800 }], children: [
      new TextRun({ text: role, font: "Calibri", size: 28, bold: true, underline: {} }), new TextRun({ text: "\tSignature:", font: "Calibri", size: 28, bold: true, underline: {} })] }),
    new Paragraph({ spacing: { before: 500, after: 0 }, children: [new TextRun({ text: "______________________________\t______________________________", font: "Calibri", size: 24 })], tabStops: [{ type: "left", position: 4800 }] }),
  ]),
  pb(),
  // Acknowledgement
  new Paragraph({ text: "Acknowledgement", heading: HeadingLevel.TITLE }),
  new Paragraph({ alignment: AlignmentType.JUSTIFIED, spacing: { after: 160 }, children: runs("We thank our advisor, **Dr. Hassen R.**, for the guidance, feedback and encouragement throughout this project. We also thank the staff of HiLCoE School of Computer Science and Technology for the knowledge and support provided during our studies, and the senior project coordinator for organizing the project process. We are grateful to the communication professionals who shared their needs with us, and to our families and friends for their patience and support.") }),
  new Paragraph({ alignment: AlignmentType.JUSTIFIED, children: runs("Finally, we acknowledge the open-source community and the researchers who published the pretrained language models and tools on which this system is built, and the AI assistants (Claude and other chatbots) that supported our work as described in Section 1.8.5.") }),
  pb(),
  // TOC
  new TableOfContents("Table of Contents", { hyperlink: true, headingStyleRange: "1-3" }),
  pb(),
  new Paragraph({ text: "List of Figures", heading: HeadingLevel.TITLE }),
  ...figures.map((f, i) => new Paragraph({ spacing: { after: 20, line: 240 }, children: [new TextRun({ text: `Figure ${i + 1}: ${f}`, size: 22 })] })),
  pb(),
  new Paragraph({ text: "List of Tables", heading: HeadingLevel.TITLE }),
  ...tables.map((t, i) => new Paragraph({ spacing: { after: 20, line: 240 }, children: [new TextRun({ text: `Table ${i + 1}: ${t}`, size: 22 })] })),
  pb(),
  // Executive summary
  new Paragraph({ text: "Executive Summary", heading: HeadingLevel.TITLE }),
  ...[
    "**Problem.** Ethiopian organizations that communicate on YouTube receive large numbers of comments written in Amharic (Ge'ez script), English and Amharic typed in Latin letters. Reading them manually is slow, and existing tools are mostly English-centred, cannot monitor continuously, and give no warning when public opinion turns negative.",
    "**Solution.** We developed Social Media Monitoring and Comment Intelligence (SMMCI), a web-based system that collects public YouTube comments through the official API, detects their language, filters spam, classifies sentiment with pretrained transformer models (AfroXLMR-AfriSenti for Amharic, Twitter-RoBERTa for English), scores user-defined aspects, groups comments into topics, and raises alerts when negative sentiment or spam exceeds configurable thresholds. Channels or single video links can be monitored, every run shows live progress, and each source gets a built-in written summary. Results are shown in a bilingual (English/Amharic) dashboard with role-based workspaces and light and dark themes; accounts support a password strength policy, e-mail verification and password recovery, and a platform administrator manages accounts through an audited admin dashboard. The system is deployed online at https://smmci.vercel.app with a public Privacy Policy and Terms of Service.",
    "**Methodology.** The project followed an iterative object-oriented approach: requirements were gathered from document review, observation of real comments and informal discussions; the system was modelled in UML; implemented with FastAPI, PostgreSQL, Next.js and Hugging Face Transformers; tested with 496 automated tests and functional end-to-end tests on real data; and evaluated on 1,500 comments labelled by the three team members.",
    "**Results.** On 71 real comments from an Ethiopian channel, the team discovered and fixed three problems that had made the analysis ineffective: an always-on brand filter, a silently failing Amharic model, and misidentification of Romanized Amharic, which made up 24% of the comments. After the fixes all 71 comments were analysed, the share of neutral labels dropped from 100% to 48%, and Romanized Amharic comments were routed to the Amharic model. A second evaluation on 368 comments from two news and interview videos confirmed the pipeline at larger scale and revealed further issues, such as Tigrinya being treated as Amharic. Against 1,500 comments labelled by the team (agreement κ = 0.776), the first version of the system reached 64.6% accuracy and only 41.8% for Romanized Amharic. Keeping emoji for the models and fine-tuning the Amharic model on the team's own labelled comments raised accuracy on unseen test comments from 65.9% to 83.4%, and for Romanized Amharic from 40% to 72%. The language of 92.3% of comments is identified correctly, and all 495 automated tests pass.",
    "**Challenges and future work.** Training models for Ethiopian languages from scratch needs large labelled datasets and long training time that were not available, so pretrained models were used and only the Amharic model was fine-tuned. The next step is a larger, independently labelled dataset, especially for Romanized Amharic and negative comments. Future work extends this to our own models for Afaan Oromo, Tigrinya and other Ethiopian languages, and to images, video and other platforms.",
  ].map((t) => new Paragraph({ alignment: AlignmentType.JUSTIFIED, spacing: { after: 140 }, children: runs(t) })),
  pb(),
  new Paragraph({ text: "Definitions, Acronyms and Abbreviations", heading: HeadingLevel.TITLE }),
];
const ACR = [
  ["ABSA", "Aspect-Based Sentiment Analysis – sentiment toward specific aspects (e.g. price, service)"],
  ["AfroXLMR", "XLM-R language model adapted to African languages"],
  ["AfriSenti", "Sentiment dataset of tweets in 14 African languages, including Amharic"],
  ["am / am-latn", "Language codes used by the system for Amharic in Ge'ez script / Amharic in Latin letters"],
  ["API", "Application Programming Interface"],
  ["Aspect", "A dimension of interest to an organization, such as price, quality or service"],
  ["bcrypt", "Password-hashing algorithm used to store passwords securely"],
  ["Brevo", "Transactional e-mail service used online to send verification and reset e-mails"],
  ["CDN", "Content Delivery Network – servers around the world that deliver a website quickly"],
  ["CSRF", "Cross-Site Request Forgery – an attack that makes a browser send unwanted requests"],
  ["Ge'ez script", "The Ethiopic writing system used for Amharic and Tigrinya"],
  ["HTTP / REST / JSON", "Web protocol / architectural style for web APIs / data format used by the API"],
  ["Fine-tuning", "Further training of a pretrained model on a smaller, task-specific labelled dataset"],
  ["HTTPS / TLS", "Encrypted web protocol / the encryption layer it uses"],
  ["LLM", "Large Language Model, such as the models behind general AI chatbots"],
  ["Neon / Render / Vercel", "Cloud services that host the database / the API / the web application"],
  ["NLP", "Natural Language Processing"],
  ["OAuth 2.0", "Standard for granting an application limited access to a user's account"],
  ["OOSE", "Object-Oriented Software Engineering"],
  ["Pretrained model", "A model trained by others on large data and reused without further training"],
  ["Platform administrator", "System operator who manages user accounts and system health (not a workspace role)"],
  ["Romanized Amharic", "Amharic written with Latin letters, e.g. \"betam des ylal\""],
  ["SMMCI", "Social Media Monitoring and Comment Intelligence (this system)"],
  ["SMTP", "Simple Mail Transfer Protocol, used to send verification and password-reset e-mails"],
  ["Source", "A YouTube channel or a single YouTube video collected for a workspace"],
  ["TF-IDF", "Term Frequency–Inverse Document Frequency weighting"],
  ["UML", "Unified Modeling Language"],
  ["Workspace", "An isolated area in the system representing one organization or brand"],
];
const acrW = [Math.round(TEXT_W * 0.28), TEXT_W - Math.round(TEXT_W * 0.28)];
front.push(new Table({ width: { size: TEXT_W, type: WidthType.DXA }, columnWidths: acrW,
  rows: [new TableRow({ tableHeader: true, children: [cell("Term", acrW[0], true), cell("Definition", acrW[1], true)] }),
    ...ACR.map(([a, b], i) => new TableRow({ children: [cell(`**${a}**`, acrW[0], false, i % 2 ? "F5F7FA" : undefined), cell(b, acrW[1], false, i % 2 ? "F5F7FA" : undefined)] }))] }));

// =================================================================== DOCUMENT
const heading = (size) => ({ run: { font: BODY, size, bold: true, color: NAVY }, paragraph: { spacing: { before: 220, after: 100, line: 276 }, keepNext: true, keepLines: true } });
const doc = new Document({
  creator: "Enku Girma, Huda Salhadin, Abel Dereje",
  title: "Social Media Monitoring and Comment Intelligence – Senior Project Final Document",
  features: { updateFields: true },
  styles: {
    default: {
      document: { run: { font: BODY, size: 24 }, paragraph: { spacing: { line: 360 } } },
      title: { run: { font: BODY, size: 32, bold: true, color: NAVY }, paragraph: { spacing: { before: 0, after: 240 }, alignment: AlignmentType.CENTER, keepNext: true } },
      heading1: { ...heading(30), paragraph: { spacing: { before: 0, after: 240, line: 276 }, keepNext: true } },
      heading2: heading(28),
      heading3: heading(26),
    },
  },
  numbering: { config: [
    { reference: "bullets", levels: [0, 1].map((level) => ({ level, format: LevelFormat.BULLET, text: level ? "–" : "•", alignment: AlignmentType.LEFT,
      style: { paragraph: { indent: { left: 720 + level * 360, hanging: 360 } } } })) },
    { reference: "numbers", levels: [{ level: 0, format: LevelFormat.DECIMAL, text: "%1.", alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 720, hanging: 360 } } } }] },
  ] },
  sections: [
    { properties: { page: { margin: { top: 1440, right: 1440, bottom: 1440, left: 1440 } } }, children: front },
    { properties: { page: { margin: { top: 1440, right: 1440, bottom: 1440, left: 1440 }, pageNumbers: { start: 1 } } },
      footers: { default: new Footer({ children: [new Paragraph({ alignment: AlignmentType.CENTER, children: [new TextRun({ children: [PageNumber.CURRENT], size: 22 })] })] }) },
      children: body },
  ],
});
Packer.toBuffer(doc).then((buf) => { fs.writeFileSync(OUT, buf); console.log("written", OUT, buf.length, "bytes;", figures.length, "figures;", tables.length, "tables"); });
