using System.Text.Json;
using OneFont;

namespace OneFontKit.Adapter;

/// <summary>
/// The one place the adapter deals with the request's <c>variations</c> argument (docs/variations.md). RecursiveAI.OneFont
/// 1.4.0 reads the default instance only and has no way to take axis coordinates, so a request for any other
/// instance of a variable font is answered with the typed error <c>unsupported-variations</c> rather than with the
/// default instance's answer. A library version that takes coordinates changes <see cref="Instance"/> to load or
/// derive the instance, and nothing else.
/// </summary>
internal static class Variations
{
    private const string Reason = "RecursiveAI.OneFont 1.4.0 reads a variable font's default instance only and takes no axis coordinates";

    /// <summary>The face to answer from for the request's <c>variations</c> (absent or empty: <paramref name="face"/> itself).</summary>
    public static FontFace Instance(FontFace face, JsonElement args)
    {
        if (args.TryGetProperty("variations", out JsonElement v) && v.ValueKind == JsonValueKind.Object
            && v.EnumerateObject().MoveNext() && face.HasTable("fvar"))
        {
            throw new OperationError("unsupported-variations", Reason);
        }

        return face;
    }

    /// <summary>The font's variation axes and named instances; 1.4.0 does not expose them.</summary>
    public static void RequireAxes() => throw new OperationError("unsupported-variations", Reason + ", and exposes no axes");
}
