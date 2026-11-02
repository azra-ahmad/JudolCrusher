import nltk
from nltk.corpus import stopwords
from nltk.tokenize import word_tokenize
from Sastrawi.Stemmer.StemmerFactory import StemmerFactory
import re
import string
import emoji

# Download NLTK data jika belum ada
for resource, package in [('tokenizers/punkt', 'punkt'), ('corpora/stopwords', 'stopwords')]:
    try:
        nltk.data.find(resource)
    except LookupError:
        nltk.download(package, quiet=True)

# Inisialisasi stemmer dan stopwords
stemmer = StemmerFactory().create_stemmer()
stop_words = set(stopwords.words('indonesian'))
custom_stopwords = {
    'aja', 'aje', 'kalo', 'nih', 'sih', 'ya', 'yang', 'yg', 'gue', 'gua', 'gw',
    'dong', 'deh', 'kan', 'gak', 'ga', 'eh', 'loh', 'kek', 'kok', 'lah', 'bro', 'coba'
}
stop_words.update(custom_stopwords)

def preprocess_text(text):
    if not text or not isinstance(text, str):
        return ""  # Validasi input untuk cegah error

    # Hapus emoji
    text = emoji.replace_emoji(text, replace='')

    # Convert to lowercase
    text = text.lower()

    # Hapus URLs
    text = re.sub(r'http[s]?://(?:[a-zA-Z]|[0-9]|[$-_@.&+]|[!*\\(\\),]|(?:%[0-9a-fA-F][0-9a-fA-F]))+', '', text)
    text = re.sub(r'www\.(?:[a-zA-Z]|[0-9]|[$-_@.&+]|[!*\\(\\),]|(?:%[0-9a-fA-F][0-9a-fA-F]))+', '', text)

    # Hapus mentions (@) dan simpan hashtags (#) sebagai kata
    text = re.sub(r'@\w+', '', text)
    text = re.sub(r'#(\w+)', r'\1', text)

    # Hapus angka standalone (tapi simpan alphanumeric seperti SLOT88)
    text = re.sub(r'\b\d+\b', '', text)  # Hapus angka murni, simpan campur huruf

    # Hapus excessive punctuation
    text = re.sub(r'[!]{2,}', '!', text)
    text = re.sub(r'[?]{2,}', '?', text)
    text = re.sub(r'[.]{2,}', '.', text)

    # Hapus punctuation lain
    text = text.translate(str.maketrans('', '', string.punctuation))

    # Hapus excessive repeated characters
    text = re.sub(r'(.)\1{3,}', r'\1\1\1', text)

    # Hapus excessive whitespace
    text = re.sub(r'\s+', ' ', text).strip()

    # Tokenizing, stemming, dan remove stopwords
    tokens = word_tokenize(text)
    tokens = [stemmer.stem(word) for word in tokens if word not in stop_words]

    return ' '.join(tokens)

# Test function untuk validasi preprocessing
def test_preprocess():
    """Test function untuk memastikan preprocessing bekerja dengan benar"""
    test_cases = [
        "SLOT88 MAXWIN GACOR!!!! https://link.com @user #jackpot 1000x",
        "Win 777 jackpot sekarang juga!!! gue aja menang loh bro",
        "Video bagus 👍👍👍 Keren bangeeeeet nih yg upload",
        "<script>alert('xss')</script> Test attack",  # Test sanitasi sederhana
        "",  # Empty string
        123  # Invalid type
    ]
    
    print("Testing preprocessing:")
    for case in test_cases:
        result = preprocess_text(case)
        print(f"'{case}' -> '{result}'")

if __name__ == "__main__":
    test_preprocess()