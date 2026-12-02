using System;
using System.Collections.Generic;
using System.Linq;
using System.Numerics;
using System.Text.Json;
using OneFont;

namespace OneFontKit.Adapter;

/// <summary>
/// <c>parse</c> (docs/ops-parse.md): loads one face, then answers each query in the request from the library's
/// public API. A refusal from the library becomes an error answer in the operation's fixed classes.
/// </summary>
internal sealed class ParseOperation : IOperation
{
    public string Name => "parse";

    public IEnumerable<string> Capabilities => ["parse-kerning", "parse-bounds", "parse-transform"];

    public void Run(Request request, Utf8JsonWriter answer)
    {
        RequestFont font = request.Fonts()[0];
        FontFace face;
        try
        {
            face = FontFace.Load(font.Data, font.Face);
        }
        catch (ArgumentOutOfRangeException)
        {
            throw new OperationError("face-index-out-of-range", $"face {font.Face} is not in the file");
        }
        catch (FontFormatException e)
        {
            throw new OperationError("invalid-font", e.Message);
        }

        try
        {
            Answer(Variations.Instance(face, request.Args), font.Data, request.Args.GetProperty("queries"), Transform(request.Args), answer);
        }
        catch (FontFormatException e)
        {
            throw new OperationError("invalid-font", e.Message);
        }
    }

    /// <summary>The request's <c>transform</c> as the library's matrix (<c>[a, b, c, d, e, f]</c> is M11, M12, M21, M22, M31, M32).</summary>
    private static Matrix3x2? Transform(JsonElement args)
    {
        if (!args.TryGetProperty("transform", out JsonElement t) || t.ValueKind != JsonValueKind.Array)
        {
            return null;
        }

        float[] m = [.. t.EnumerateArray().Select(n => n.GetSingle())];
        return m.Length == 6 ? new Matrix3x2(m[0], m[1], m[2], m[3], m[4], m[5]) : throw new UnsupportedCase("transform is not six numbers");
    }

    private static void Answer(FontFace face, byte[] fileBytes, JsonElement queries, Matrix3x2? transform, Utf8JsonWriter w)
    {
        w.WriteString("status", "ok");
        foreach (JsonProperty q in queries.EnumerateObject())
        {
            switch (q.Name)
            {
                case "tables":
                    w.WriteStartObject("tables");
                    foreach (JsonElement tag in q.Value.EnumerateArray())
                    {
                        w.WriteBoolean(tag.GetString()!, face.HasTable(tag.GetString()!));
                    }

                    w.WriteEndObject();
                    break;
                case "metrics":
                    w.WriteStartObject("metrics");
                    foreach (JsonElement name in q.Value.EnumerateArray())
                    {
                        Metric(face, name.GetString()!, w);
                    }

                    w.WriteEndObject();
                    break;
                case "names":
                    w.WriteStartObject("names");
                    foreach (JsonElement role in q.Value.EnumerateArray())
                    {
                        string? text = role.GetString() switch
                        {
                            "family" => face.FamilyName,
                            "subfamily" => face.SubfamilyName,
                            "full" => face.FullName,
                            "postscript" => face.PostScriptName,
                            string other => throw new UnsupportedCase($"name role {other}"),
                            _ => null,
                        };
                        w.WriteString(role.GetString()!, text);
                    }

                    w.WriteEndObject();
                    break;
                case "cmap":
                    w.WriteStartObject("cmap");
                    foreach (JsonElement cp in q.Value.EnumerateArray())
                    {
                        w.WriteNumber(cp.GetInt32().ToString(System.Globalization.CultureInfo.InvariantCulture), face.GetGlyphIndex(cp.GetInt32()));
                    }

                    w.WriteEndObject();
                    break;
                case "glyphs":
                    w.WriteStartObject("glyphs");
                    foreach (JsonElement g in q.Value.EnumerateArray())
                    {
                        int gid = g.GetInt32();
                        w.WriteStartObject(gid.ToString(System.Globalization.CultureInfo.InvariantCulture));
                        w.WriteNumber("advance", Whole(face.GetAdvance(gid)));
                        w.WriteNumber("lsb", Whole(face.GetLeftSideBearing(gid)));
                        w.WriteEndObject();
                    }

                    w.WriteEndObject();
                    break;
                case "outlines":
                    w.WriteStartObject("outlines");
                    foreach (JsonElement g in q.Value.EnumerateArray())
                    {
                        int gid = g.GetInt32();
                        w.WriteStartArray(gid.ToString(System.Globalization.CultureInfo.InvariantCulture));
                        if (transform is { } matrix)
                        {
                            face.GetOutline(gid).Write(new JsonSink(w), matrix);
                        }
                        else
                        {
                            face.GetOutline(gid).Write(new JsonSink(w));
                        }

                        w.WriteEndArray();
                    }

                    w.WriteEndObject();
                    break;
                case "advances":
                    w.WriteStartObject("advances");
                    foreach (JsonElement g in q.Value.EnumerateArray())
                    {
                        w.WriteNumber(g.GetInt32().ToString(System.Globalization.CultureInfo.InvariantCulture), Whole(face.GetAdvance(g.GetInt32())));
                    }

                    w.WriteEndObject();
                    break;
                case "kerning":
                    w.WriteStartObject("kerning");
                    foreach (JsonElement pair in q.Value.EnumerateArray())
                    {
                        int left = pair[0].GetInt32();
                        int right = pair[1].GetInt32();
                        w.WriteNumber(FormattableString.Invariant($"{left},{right}"), face.GetKerning(left, right));
                    }

                    w.WriteEndObject();
                    break;
                case "bounds":
                    w.WriteStartObject("bounds");
                    foreach (JsonElement g in q.Value.EnumerateArray())
                    {
                        int gid = g.GetInt32();
                        GlyphOutline outline = face.GetOutline(gid);
                        w.WriteStartObject(gid.ToString(System.Globalization.CultureInfo.InvariantCulture));
                        Box(w, "tight", outline.TightBox());
                        Box(w, "control", outline.ControlBox());
                        w.WriteEndObject();
                    }

                    w.WriteEndObject();
                    break;
                case "axes":
                    Variations.WriteAxes(face, w);
                    break;
                case "instance_names":
                    Variations.WriteInstanceNames(face, w);
                    break;
                case "variations":
                    Variations.WriteCoordinates(face, w);
                    break;
                case "normalized":
                    Variations.WriteNormalized(face, w);
                    break;
                case "faces":
                    w.WriteNumber("faces", FontFace.GetFaceCount(fileBytes));
                    break;
                case "style":
                    w.WriteStartObject("style");
                    w.WriteBoolean("is_bold", face.IsBold);
                    w.WriteBoolean("is_italic", face.IsItalic);
                    w.WriteEndObject();
                    break;
                case "table_digests":
                    w.WriteStartObject("table_digests");
                    foreach (JsonElement tag in q.Value.EnumerateArray())
                    {
                        string t = tag.GetString()!;
                        if (!face.HasTable(t))
                        {
                            w.WriteNull(t);
                            continue;
                        }

                        byte[] bytes = face.GetTable(t).ToArray();
                        w.WriteStartObject(t);
                        w.WriteNumber("length", bytes.Length);
                        w.WriteString("sha256", Convert.ToHexString(System.Security.Cryptography.SHA256.HashData(bytes)).ToLowerInvariant());
                        w.WriteEndObject();
                    }

                    w.WriteEndObject();
                    break;
                case "load":
                    break;
                default:
                    throw new UnsupportedCase($"query {q.Name}");
            }
        }
    }

    /// <summary>
    /// The font's <c>OS/2.usWeightClass</c> as stored. The library's <c>Weight</c> follows the <c>wght</c> axis at an
    /// instance, which the contract does not (docs/ops-parse.md, <c>weight</c>), so the field is read from the table.
    /// A font without an <c>OS/2</c> table has no field to state, and the library's own default is passed on.
    /// </summary>
    private static int WeightClass(FontFace face)
    {
        byte[] os2 = face.GetTable("OS/2").ToArray();
        return os2.Length >= 6 ? (os2[4] << 8) | os2[5] : face.Weight;
    }

    private static void Box(Utf8JsonWriter w, string name, (float X0, float Y0, float X1, float Y1) box)
    {
        w.WriteStartArray(name);
        w.WriteNumberValue(box.X0);
        w.WriteNumberValue(box.Y0);
        w.WriteNumberValue(box.X1);
        w.WriteNumberValue(box.Y1);
        w.WriteEndArray();
    }

    private static int Whole(double v) => (int)Math.Round(v);

    private static void Metric(FontFace face, string name, Utf8JsonWriter w)
    {
        FontMetrics m = face.Metrics;
        switch (name)
        {
            case "units_per_em": w.WriteNumber(name, face.UnitsPerEm); break;
            case "glyph_count": w.WriteNumber(name, face.GlyphCount); break;
            case "outline_format": w.WriteString(name, face.HasTable("CFF2") ? "cff2" : face.IsCff ? "cff" : "truetype"); break;
            case "ascender": w.WriteNumber(name, Whole(m.Ascender)); break;
            case "descender": w.WriteNumber(name, Whole(m.Descender)); break;
            case "line_gap": w.WriteNumber(name, Whole(m.LineGap)); break;
            case "weight": w.WriteNumber(name, WeightClass(face)); break;
            case "underline_position": w.WriteNumber(name, Whole(m.UnderlinePosition)); break;
            case "underline_thickness": w.WriteNumber(name, Whole(m.UnderlineThickness)); break;
            case "strikeout_position": w.WriteNumber(name, Whole(m.StrikeoutPosition)); break;
            case "strikeout_size": w.WriteNumber(name, Whole(m.StrikeoutSize)); break;
            case "x_height": w.WriteNumber(name, Whole(m.XHeight)); break;
            case "cap_height": w.WriteNumber(name, Whole(m.CapHeight)); break;
            case "subscript_y_offset": w.WriteNumber(name, Whole(face.SubscriptYOffset)); break;
            case "superscript_y_offset": w.WriteNumber(name, Whole(face.SuperscriptYOffset)); break;
            default: throw new UnsupportedCase($"metric {name}");
        }
    }

    /// <summary>Writes each segment the library replays as one command array of the answer.</summary>
    private sealed class JsonSink(Utf8JsonWriter w) : IOutlineSink
    {
        public void MoveTo(float x, float y) => Command("M", x, y);

        public void LineTo(float x, float y) => Command("L", x, y);

        public void QuadTo(float cx, float cy, float x, float y) => Command("Q", cx, cy, x, y);

        public void CubicTo(float c1x, float c1y, float c2x, float c2y, float x, float y) => Command("C", c1x, c1y, c2x, c2y, x, y);

        public void Close() => Command("Z");

        private void Command(string verb, params float[] numbers)
        {
            w.WriteStartArray();
            w.WriteStringValue(verb);
            foreach (float n in numbers)
            {
                w.WriteNumberValue(n);
            }

            w.WriteEndArray();
        }
    }
}
