using System;
using System.Linq;

namespace MeetingTranslator;

// Keep the newest words open for revision. Speak a prefix only after it repeats.
internal sealed class PhraseBuffer
{
    private string[] previous = [];
    private string[] spoken = [];
    private static string Word(string value) => value.Trim('.', ',', '?', '!', ';', ':').ToLowerInvariant();

    public string Update(string text, bool final)
    {
        var words = text.Split(' ', StringSplitOptions.RemoveEmptyEntries);
        int common = 0;
        while (common < Math.Min(words.Length, previous.Length) &&
               Word(words[common]) == Word(previous[common])) common++;
        int end = final ? words.Length : Math.Min(common, Math.Max(0, words.Length - 2));
        bool matches = words.Length >= spoken.Length &&
            spoken.Select(Word).SequenceEqual(words.Take(spoken.Length).Select(Word));
        string result = "";
        if (matches && end > spoken.Length && (final || end - spoken.Length >= 4))
        {
            result = string.Join(" ", words[spoken.Length..end]);
            spoken = words[..end];
        }
        else if (!matches && final && words.Length > 0)
        {
            result = "Correction. " + text;
        }
        previous = final ? [] : words;
        if (final) spoken = [];
        return result;
    }
}
