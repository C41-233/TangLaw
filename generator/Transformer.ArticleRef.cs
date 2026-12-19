using System;
using System.Collections.Generic;
using System.Text;
using System.Xml;

namespace Generator;

internal partial class Transformer
{

    private static void TransformArticleRef(XmlElement root)
    {
        foreach (XmlElement node in root.SelectNodes(".//article-ref"))
        {
            var text = node.InnerText.Trim();
            var span = root.OwnerDocument.CreateElement("span");
            span.SetAttribute("class", "article-ref");

            // Format: X.Y-Z  or  X-Z  or  X.Y  or  X
            // X = article number, Y = sub-article number (optional), Z = paragraph number (optional)
            int paragraphNum = 0;
            string seqNumber;

            var dashIndex = text.LastIndexOf('-');
            if (dashIndex >= 0)
            {
                seqNumber = text[..dashIndex];
                paragraphNum = int.Parse(text[(dashIndex + 1)..]);
            }
            else
            {
                seqNumber = text;
            }

            if (Main.Instance.ArticleLawMap.TryGetValue(seqNumber, out var law) && law != null)
            {
                var paragraphs = SplitParagraphs(law);
                if (paragraphNum > 0)
                {
                    if (paragraphNum <= paragraphs.Count)
                    {
                        span.InnerText = $"「{paragraphs[paragraphNum - 1]}」";
                    }
                }
                else if (paragraphs.Count <= 1)
                {
                    // 单段（或空条文）：整体引用，与旧形一致
                    span.InnerText = $"「{law}」";
                }
                else
                {
                    // 多段且未指明段号：逐段分别列出，等价于连写 <article-ref>X-1</article-ref><article-ref>X-2</article-ref>…
                    XmlNode? previous = null;
                    foreach (var paragraph in paragraphs)
                    {
                        var part = root.OwnerDocument.CreateElement("span");
                        part.SetAttribute("class", "article-ref");
                        part.InnerText = $"「{paragraph}」";
                        if (previous == null)
                        {
                            Replace(node, part);
                        }
                        else
                        {
                            previous.ParentNode.InsertAfter(part, previous);
                        }
                        previous = part;
                    }
                    continue;
                }
            }

            Replace(node, span);
        }
    }

    // 条文按空行分段；段内相邻行合并（行间保留换行）
    private static List<string> SplitParagraphs(string law)
    {
        var paragraphs = new List<string>();
        var sb = new StringBuilder();
        foreach (var line in law.Replace("\r\n", "\n").Replace('\r', '\n').Split('\n'))
        {
            if (string.IsNullOrWhiteSpace(line))
            {
                if (sb.Length > 0) { paragraphs.Add(sb.ToString().TrimEnd()); sb.Clear(); }
            }
            else
            {
                if (sb.Length > 0) sb.AppendLine();
                sb.Append(line.Trim());
            }
        }
        if (sb.Length > 0) paragraphs.Add(sb.ToString().TrimEnd());
        return paragraphs;
    }

}
