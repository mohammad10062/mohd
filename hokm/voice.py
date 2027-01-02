# Makes every sentence with the natural Persian voice, once, at install time.  Without it the simple built-in voice stays
import glob, json, os, sys, wave
def speak(V, text, path):
    import piper
    c = getattr(piper, 'SynthesisConfig', None); k = {'syn_config': c(length_scale=.95)} if c else {}
    with wave.open(path + '.tmp', 'wb') as f: V.synthesize_wav(text, f, **k)
    if os.path.getsize(path + '.tmp') < 8000: raise ValueError('empty')
    os.replace(path + '.tmp', path)
if __name__ == '__main__':
    from lines import LINES
    from piper import PiperVoice
    V = PiperVoice.load(sorted(glob.glob(sys.argv[1] + '/fa_IR-*.onnx'))[0]); D = os.path.dirname(os.path.abspath(__file__)) + '/voice'; n = 0
    for k, L in LINES.items():
        for i, s in enumerate(L): speak(V, s, '%s/%s-%d.wav' % (D, k, i)); n += 1
    json.dump({'ext': 'wav'}, open(D + '/list.json', 'w')); print('SEDA:', n, 'JOMLE')
