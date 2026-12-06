import re
import nltk

from nltk.tokenize import word_tokenize
from nltk.corpus import stopwords, wordnet
from nltk.stem import WordNetLemmatizer
from nltk import pos_tag


def download_nltk_resources():

    resources = {
        'punkt_tab': 'tokenizers/punkt_tab',
        'stopwords': 'corpora/stopwords',
        'wordnet': 'corpora/wordnet',
        'omw-1.4': 'corpora/omw-1.4',
        'averaged_perceptron_tagger_eng':
            'taggers/averaged_perceptron_tagger_eng'
    }

    for package, path in resources.items():

        try:
            nltk.data.find(path)

        except LookupError:
            nltk.download(package, quiet=True)


download_nltk_resources()


stop_words = set(stopwords.words('english'))

stop_words.difference_update({'no', 'nor', 'not'})


lemmatizer = WordNetLemmatizer()


def clean_text(text):

    text = text.lower()

    text = re.sub(r'\b\d+\b', '', text)

    text = re.sub(r'[^\w\s]', ' ', text)

    text = re.sub(r'\s+', ' ', text).strip()

    return text


def tokenize_text(text):

    tokens = word_tokenize(text)

    return tokens


def remove_stopwords(tokens):

    filtered_tokens = [
        word for word in tokens
        if word not in stop_words
    ]

    return filtered_tokens


def lemmatize_text(tokens):

    tagged_words = pos_tag(tokens)

    lemmatized_tokens = []

    for word, tag in tagged_words:

        if tag.startswith('J'):
            pos = wordnet.ADJ

        elif tag.startswith('V'):
            pos = wordnet.VERB

        elif tag.startswith('N'):
            pos = wordnet.NOUN

        elif tag.startswith('R'):
            pos = wordnet.ADV

        else:
            pos = wordnet.NOUN

        lemmatized_tokens.append(
            lemmatizer.lemmatize(word, pos)
        )

    return lemmatized_tokens


def reconstruct_text(tokens):

    return ' '.join(tokens)


def preprocess_text(text):

    text = clean_text(text)

    tokens = tokenize_text(text)

    tokens = remove_stopwords(tokens)

    tokens = lemmatize_text(tokens)

    processed_text = reconstruct_text(tokens)

    return processed_text