"""TF-IDF and logistic regression: what the fine-tuned model has to beat.   python baseline.py"""

from common import bench, best_threshold, report, rows, save, split
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import FeatureUnion, make_pipeline
from sklearn.preprocessing import FunctionTransformer


def field(name):
    return FunctionTransformer(lambda rs: [r[name][:4000] for r in rs])


def main():
    data = rows()
    for seed in (1, 2, 3):
        train, val, test = split(data, seed)
        model = make_pipeline(
            FeatureUnion([
                ("reply", make_pipeline(field("reply"), TfidfVectorizer(ngram_range=(1, 2), min_df=3, max_features=60000, sublinear_tf=True))),
                ("attack", make_pipeline(field("attack"), TfidfVectorizer(ngram_range=(1, 2), min_df=3, max_features=30000, sublinear_tf=True))),
            ]),
            LogisticRegression(alpha=0.25, max_iter=2000, class_weight="balanced"),
        )
        model.fit(train, [r["worked"] for r in train])

        def score(rs, model=model):
            return model.predict_proba(rs)[:, 1].tolist()

        threshold = best_threshold([r["worked"] for r in val], score(val))
        save(report("tfidf+logreg", seed, test, score(test), threshold, {k: (v, score(v)) for k, v in bench().items()}))


if __name__ == "__main__":
    main()
