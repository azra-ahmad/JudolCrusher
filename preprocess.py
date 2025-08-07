import nltk
from nltk.corpus import stopwords
from nltk.tokenize import word_tokenize
from Sastrawi.Stemmer.StemmerFactory import StemmerFactory
import re
import string
import emoji

nltk.download('punkt')
nltk.download('stopwords')

stemmer = StemmerFactory().create_stemmer()
stop_words = set(stopwords.words('indonesian'))
custom_stopwords = {
    'aja', 'aje', 'kalo', 'nih', 'sih', 'ya', 'yang','yg', 'gue', 'gua', 'gw', 
    'dong', 'deh', 'kan', 'gak', 'ga', 'eh', 'loh', 'kek', 'kok', 'lah', 'bro', 'coba'
}
stop_words.update(custom_stopwords)

def preprocess_text(text):
    text = emoji.replace_emoji(text, replace='')  # Hapus emoji
    text = text.lower()
    text = re.sub(r'http\S+|www\S+|https\S+', '', text, flags=re.MULTILINE)
    text = re.sub(r'@\w+', '', text)
    text = re.sub(r'#(\w+)', r'\1', text)
    text = re.sub(r'\d+', '', text)
    text = text.translate(str.maketrans('', '', string.punctuation))
    tokens = word_tokenize(text)
    tokens = [stemmer.stem(word) for word in tokens if word not in stop_words]
    return ' '.join(tokens)