using System;
using System.Threading.Channels;
using System.Threading.Tasks;
using System.Windows;
using Microsoft.CognitiveServices.Speech;
using Microsoft.CognitiveServices.Speech.Audio;
using Microsoft.CognitiveServices.Speech.Translation;

namespace MeetingTranslator;

public partial class MainWindow : Window
{
    private TranslationRecognizer? active;
    private SpeechSynthesizer? speaker;
    private AudioConfig? microphone;
    private Channel<string>? queue;
    private Task? playback;
    private bool closing;
    public MainWindow()
    {
        InitializeComponent();
        Region.Text = Environment.GetEnvironmentVariable("SPEECH_REGION") ?? "";
        KeyBox.Password = Environment.GetEnvironmentVariable("SPEECH_KEY") ?? "";
        Closing += async (_, e) =>
        {
            if (closing || active == null) return;
            e.Cancel = true;
            closing = true;
            await Finish("Stopped");
            Close();
        };
    }
    private async void Start(object sender, RoutedEventArgs e)
    {
        string key = KeyBox.Password.Trim(), region = Region.Text.Trim();
        if (key.Length == 0 || region.Length == 0)
        {
            Status.Text = "Enter the region and key from your Azure Speech resource.";
            return;
        }
        StartButton.IsEnabled = KeyBox.IsEnabled = Region.IsEnabled = false;
        Status.Text = "Connecting...";
        Urdu.Clear(); English.Clear();
        try
        {
            var config = SpeechTranslationConfig.FromSubscription(key, region);
            config.SpeechRecognitionLanguage = "ur-PK";
            config.AddTargetLanguage("en");
            microphone = AudioConfig.FromDefaultMicrophoneInput();
            var recognizer = new TranslationRecognizer(config, microphone);
            active = recognizer;
            var voice = SpeechConfig.FromSubscription(key, region);
            voice.SpeechSynthesisVoiceName = "en-US-JennyNeural";
            speaker = new SpeechSynthesizer(voice);
            var phrases = new PhraseBuffer();
            queue = Channel.CreateUnbounded<string>();
            playback = Play(recognizer, speaker, queue.Reader);
            void Receive(TranslationRecognitionResult result, bool final)
            {
                Dispatcher.BeginInvoke(new Action(() =>
                {
                    if (active != recognizer) return;
                    Urdu.Text = result.Text;
                    result.Translations.TryGetValue("en", out var translation);
                    English.Text = translation ?? "";
                    var chunk = phrases.Update(English.Text, final);
                    if (chunk.Length > 0) queue?.Writer.TryWrite(chunk);
                }));
            }
            recognizer.Recognizing += (_, a) => Receive(a.Result, false);
            recognizer.Recognized += (_, a) => Receive(a.Result, true);
            recognizer.Canceled += (_, a) => Dispatcher.InvokeAsync(async () =>
            {
                if (active == recognizer) await Finish("Recognition stopped: " + a.ErrorCode + ". Check your region, key, quota and microphone.");
            });
            await recognizer.StartContinuousRecognitionAsync();
            if (active == recognizer) { Status.Text = "Listening"; StopButton.IsEnabled = true; }
        }
        catch (Exception ex) { await Finish("Could not start. Check your audio devices and Azure settings. (" + ex.GetType().Name + ")"); }
    }
    private async Task Play(TranslationRecognizer owner, SpeechSynthesizer voice, ChannelReader<string> reader)
    {
        try
        {
            await foreach (var text in reader.ReadAllAsync())
            {
                if (active != owner) break;
                using var result = await voice.SpeakTextAsync(text);
                if (result.Reason != ResultReason.SynthesizingAudioCompleted) throw new InvalidOperationException();
            }
        }
        catch
        {
            _ = Dispatcher.BeginInvoke(new Action(async () =>
            {
                if (active == owner) await Finish("English playback failed. Check the output device and Azure settings.");
            }));
        }
    }
    private async void Stop(object sender, RoutedEventArgs e) => await Finish("Stopped");
    private async Task Finish(string message)
    {
        var rec = active; active = null; StopButton.IsEnabled = false;
        queue?.Writer.TryComplete();
        try
        {
            await Task.WhenAll(rec?.StopContinuousRecognitionAsync() ?? Task.CompletedTask,
                speaker?.StopSpeakingAsync() ?? Task.CompletedTask);
            if (playback != null) await playback;
        }
        catch { message += " Audio connection closed."; }
        rec?.Dispose(); speaker?.Dispose(); microphone?.Dispose();
        queue = null; playback = null; speaker = null; microphone = null;
        Status.Text = message;
        StartButton.IsEnabled = KeyBox.IsEnabled = Region.IsEnabled = true;
    }
}

