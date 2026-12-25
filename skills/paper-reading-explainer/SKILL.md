---
name: paper-reading-explainer
description: >-
  Formats academic paper reading, translation, and technical explanation into a
  strict three-part structure per paragraph (Original English Paragraph ->
  Chinese Translation -> Explanation & Extension). Use whenever the user asks to
  read, translate, interpret, or break down an academic paper, abstract,
  section, or appendix.
---

# 论文精读与三段式解释规范 (Paper Reading Explainer)

当用户要求读取、精读、翻译或解读学术论文（摘要、正文章节、附录或指定段落）时，必须严格遵守以下工作流与输出格式。

## 1. 读取与核验原则（先拿原文，再做解读）

1. **优先获取原文**：若提供的是本地文件、arXiv 编号或 URL，先提取/读取对应段落的逐字英文原文，再开始输出；若无法获取全文，必须明确说明受限范围，严禁凭记忆编造英文原文或未核验的技术细节。
2. **分段粒度**：按论文自然段落逐段输出；若段落极短（如 1–2 句的小节过渡句），可合并为一个逻辑段，并在标题中标明所属章节与页/行范围（如 `### Section II-C · 第 1 段`）。
3. **公式与术语保真**：保留原文中的数学符号、变量名、数据集与方法名，不在翻译中随意改写符号。

## 2. 标准输出格式（每段严格三部分）

每个段落严格按以下三个小节依次输出，不得省略或调换顺序：

```markdown
### 原文（英文）段落

> [逐字粘贴论文英文原文；仅修正 PDF 提取产生的行尾连字符断词，不改动原文用词]

---

### 中文翻译

[忠实、通顺的中文学术翻译。关键专有名词可在首次出现时用括号保留英文原词，如“类别级程序化生成器（category-level procedural generator）”。]

---

### 解释和拓展

1. **核心意思与动机**：[用直白的话点明这段到底在解决什么痛点、提出了什么机制]
2. **上下文关联**：[结合同篇论文的前后章节、实验结果或附录细节，说明设计依据与权衡]
3. **拓展与对比（按需）**：[与同领域代表性工作/基线的差异，或对当前工程实践的启发；仅陈述已核验的事实，推断部分明确标注为推断]
```

## 3. 执行注意事项

- 若用户一次性指定整节或整篇论文，且篇幅较长，可先按该格式输出前 1–2 个核心段落，或按逻辑小节分段连续输出，确保“原文—翻译—解释”一一对应、不跳段、不混写。
- 禁止把多段英文缩成摘要后当作“原文（英文）段落”。
