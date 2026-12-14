using Generator.Utils;
using System;
using System.Collections.Generic;
using System.Text;
using System.Text.RegularExpressions;
using System.Xml;
using static System.Collections.Specialized.BitVector32;

namespace Generator;

internal partial class Transformer
{

    private readonly XmlDocument doc;

    private string title;

    public Transformer(XmlDocument doc)
    {
        this.doc = doc;
    }

    public void AddTitle(string value)
    {
        title = value;
    }

    public void Run()
    {
        TransformNormal(doc.DocumentElement);
        TransformHeader();
        TransformLaw();
        TransformSrc();
        TransformWord(doc.DocumentElement);
        TransformToc(doc.DocumentElement);
        TransformContainer();
    }

    private static void TransformNormal(XmlElement root)
    {
        TransformXTable(root);
        TransformArticleLink(root);
        TransformArticleRef(root);
        TransformText(root);
    }

    private static void TransformArticleLink(XmlElement root)
    {
        foreach (XmlElement node in root.SelectNodes(".//article"))
        {
            var text = node.InnerText.Trim();
            var a = root.OwnerDocument.CreateElement("a");
            a.SetAttribute("href", $"{text}.html");
            a.SetAttribute("class", "link-article");
            ReplaceTag(node, a);

            if (text.Contains("."))
            {
                var tokens = text.Split(".");
                var number = int.Parse(tokens[0]);
                var number2 = int.Parse(tokens[1]);
                a.InnerText = $"第{Chinese.Parse(number)}条之{Chinese.Parse(number2)}";
            }
            else
            {
                var number = int.Parse(text);
                a.InnerText = $"第{Chinese.Parse(number)}条";
            }
        }
    }

    private void TransformHeader()
    {
        var header = doc.CreateElement("header");

        var h1 = doc.CreateElement("h1");
        h1.InnerText = title;

        header.AppendChild(h1);
        doc.DocumentElement.PrependChild(header);
    }

    private void TransformLaw()
    {
        foreach (XmlElement node in doc.SelectNodes(".//law"))
        {
            TransformText(node);
            var div = doc.CreateElement("div");
            div.SetAttribute("class", "law");
            ReplaceTag(node, div);
        }
    }
    
    private void TransformSrc()
    {
        // src要挪到最后
        foreach (XmlElement node in doc.SelectNodes(".//src"))
        {
            var parent = node.ParentNode;
            TransformText(node);
            var div = doc.CreateElement("div");
            div.SetAttribute("class", "src");
            div.InnerXml = node.InnerXml;
            Remove(node);
            parent.AppendChild(div);
        }
    }

    private static void TransformWord(XmlElement root, HashSet<string>? expanding = null, int depth = 1)
    {
        expanding ??= new HashSet<string>();
        var doc = root.OwnerDocument;
        foreach (XmlElement node in root.SelectNodes(".//word"))
        {
            var name = node.GetAttribute("value");

            if (expanding.Contains(name))
            {
                Remove(node);
                continue;
            }

            var word = doc.CreateElement("div");
            word.SetAttribute("class", "word");

            var title = doc.CreateElement("div");
            title.SetAttribute("class", "world-title");
            title.InnerText = name;
            word.AppendChild(title);

            var content = doc.CreateElement("div");
            content.SetAttribute("class", "word-content");

            if (!Main.Instance.Words.TryGetValue(name, out var wordContent))
            {
                throw new SourceException($"引用的词条「{name}」未定义（需在 src\\释义 目录下存在「{name}.xml」）");
            }
            content.InnerXml = wordContent;
            TransformNormal(content);

            word.AppendChild(content);

            if (depth < 2)
            {
                expanding.Add(name);
                TransformWord(word, expanding, depth + 1);
                expanding.Remove(name);
            }

            Replace(node, word);
        }
    }

    // <toc/>：在此处插入本页目录；目录由页内 h2-h6 生成，点击跳转到对应标题
    private static void TransformToc(XmlElement root)
    {
        var tocs = new List<XmlElement>();
        foreach (XmlElement node in root.SelectNodes(".//toc"))
        {
            tocs.Add(node);
        }
        if (tocs.Count == 0)
        {
            return;
        }

        // 为全页 h2-h6 分配层级编号锚点 id，并按文档序记录目录项
        var counters = new int[7]; // counters[level]：该级当前序号，上级推进时下级清零
        var items = new List<(int Level, string Id, string Text)>();
        foreach (XmlElement heading in root.SelectNodes(".//h2|.//h3|.//h4|.//h5|.//h6"))
        {
            var level = heading.Name[1] - '0';
            counters[level]++;
            for (var i = level + 1; i <= 6; i++)
            {
                counters[i] = 0;
            }
            var id = "toc-" + string.Join("-", counters[2..(level + 1)]);
            heading.SetAttribute("id", id);
            items.Add((level, id, System.Net.WebUtility.HtmlEncode(heading.InnerText.Trim())));
        }

        // 页面没有标题时目录无从生成，直接移除标记
        var inner = "";
        if (items.Count > 0)
        {
            // 生成嵌套列表：h2 为最外层条目，层级越深列表越靠里
            var html = new StringBuilder("<ul>");
            var prev = 1;
            var open = false;
            foreach (var item in items)
            {
                var depth = item.Level - 1;
                if (open)
                {
                    if (depth > prev)
                    {
                        // 跳级：在上一条目内补开子列表
                        for (var i = prev; i < depth; i++)
                        {
                            html.Append("<ul>");
                        }
                    }
                    else
                    {
                        html.Append("</li>");
                        for (var i = depth; i < prev; i++)
                        {
                            html.Append("</ul></li>");
                        }
                    }
                }
                else
                {
                    // 首条目即跳级：补开缺失的父级列表
                    for (var i = 1; i < depth; i++)
                    {
                        html.Append("<ul>");
                    }
                }
                prev = depth;
                html.Append($"<li><a href=\"#{item.Id}\">{item.Text}</a>");
                open = true;
            }
            if (open)
            {
                html.Append("</li>");
                for (var i = 1; i < prev; i++)
                {
                    html.Append("</ul></li>");
                }
            }
            html.Append("</ul>");
            inner = html.ToString();
        }

        foreach (var toc in tocs)
        {
            if (inner.Length == 0)
            {
                Remove(toc);
                continue;
            }
            var nav = toc.OwnerDocument.CreateElement("nav");
            nav.SetAttribute("class", "toc");
            nav.InnerXml = inner;
            toc.ParentNode.ReplaceChild(nav, toc);
        }
    }

    private void TransformContainer()
    {
        var div = doc.CreateElement("div");
        div.SetAttribute("class", "container");
        foreach (XmlNode node in doc.DocumentElement.ChildNodes)
        {
            div.AppendChild(node.CloneNode(true));
        }
        doc.DocumentElement.RemoveAll();
        doc.DocumentElement.AppendChild(div);
    }

    private static void TransformText(XmlElement node)
    {
        var splits = new List<(string, bool)>();
        var current = new StringBuilder();
        foreach (var child in node.ChildNodes)
        {
            if (child is XmlText text)
            {
                var raw = text.InnerText.Replace("\r\n", "\n").Replace('\r', '\n');
                if (raw.Length == 0)
                {
                    continue;
                }
                var lines = raw.Split("\n");
                for (int i = 0; i < lines.Length; i++)
                {
                    string? line = lines[i];
                    if (line.Trim().Length == 0)
                    {
                        // 文本以换行开头（紧邻前一个内容的行尾换行），软换行连接前文
                        if (i == 0 && raw.StartsWith('\n'))
                        {
                            if (current.Length > 0)
                            {
                                current.AppendLine();
                            }
                            continue;
                        }
                        // 文本以换行结尾（行尾换行），前面的行已追加换行
                        if (i == lines.Length - 1 && raw.EndsWith('\n'))
                        {
                            continue;
                        }
                        // 真正的空行：段落分隔
                        if (current.Length > 0)
                        {
                            splits.Add((current.ToString(), true));
                            current.Clear();
                        }
                        continue;
                    }
                    current.Append(line.Trim());
                    if (i < lines.Length - 1)
                    {
                        current.AppendLine();
                    }
                }
            }
            else if (child is XmlElement element)
            {
                if (element.Name == "a")
                {
                    current.Append(element.OuterXml);
                }
                else if (element.Name == "span")
                {
                    current.Append(element.OuterXml);
                }
                else
                {
                    if (current.Length > 0)
                    {
                        splits.Add((current.ToString(), true));
                        current.Clear();
                    }
                    var xml = element.OuterXml;
                    if (element.Name == "table")
                        xml = xml.Replace("\\n", "<br/>");
                    splits.Add((xml, false));
                }
            }
        }
        if (current.Length > 0)
        {
            splits.Add((current.ToString(), true));
        }
        current.Clear();

        node.InnerXml = "";
        foreach (var kv in splits)
        {
            if (kv.Item2)
            {
                current.Append($"<p>{kv.Item1}</p>");
            }
            else
            {
                current.Append(kv.Item1);
            }
        }
        node.InnerXml = current.ToString();
    }

    private static void Remove(XmlNode node)
    {
        node.ParentNode.RemoveChild(node);
    }

    private static void ReplaceTag(XmlElement from, XmlElement to)
    {
        to.InnerXml = from.InnerXml;
        from.ParentNode.ReplaceChild(to, from);
    }

    private static void Replace(XmlElement from, XmlElement to)
    {
        from.ParentNode.ReplaceChild(to, from);
    }

}
