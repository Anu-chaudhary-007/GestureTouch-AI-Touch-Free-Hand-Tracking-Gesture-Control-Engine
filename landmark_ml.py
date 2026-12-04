"""Binary landmark classifiers trained against recorded unknown gestures."""
from itertools import combinations
from pathlib import Path
from tempfile import TemporaryDirectory

import cv2
import numpy as np


def features(points):
    p = np.asarray(points, np.float32)
    p = (p - p[0]) / max(float(np.linalg.norm(p[5] - p[17])), 1e-5)
    tips = (4, 8, 12, 16, 20)
    bones = np.diff(p[1:].reshape(5, 4, 3), axis=1)
    unit = bones / np.maximum(np.linalg.norm(bones, axis=2, keepdims=True), 1e-5)
    bends = (unit[:, 1:] * unit[:, :-1]).sum(axis=2)
    gaps = [np.linalg.norm(p[a]-p[b]) for a,b in combinations(tips, 2)]
    normal = np.cross(p[5], p[17])
    return np.asarray([*p.ravel(), *bends.ravel(), *gaps, *normal], np.float32)


def fit(name, x, y):
    if name == "Forest":
        model = cv2.ml.RTrees_create()
        model.setMaxDepth(9)
        model.setMinSampleCount(2)
        model.setTermCriteria((cv2.TERM_CRITERIA_MAX_ITER, 40, 0))
        target = y.astype(np.int32)
    else:
        model = cv2.ml.ANN_MLP_create()
        model.setLayerSizes(np.array([x.shape[1], 20, 1], np.int32))
        model.setActivationFunction(cv2.ml.ANN_MLP_SIGMOID_SYM)
        model.setTrainMethod(cv2.ml.ANN_MLP_RPROP)
        model.setTermCriteria((cv2.TERM_CRITERIA_MAX_ITER, 120, 0))
        target = (2*y-1).astype(np.float32).reshape(-1, 1)
    model.train(x, cv2.ml.ROW_SAMPLE, target)
    return model


def confidence(name, model, x):
    if name == "Forest":
        votes = model.getVotes(x, 0)
        return votes[1:, votes[0] == 1].ravel() / votes[1:].sum(axis=1)
    return np.clip((model.predict(x)[1].ravel()+1)/2, 0, 1)


def train(examples, negative, threshold):
    classes = [[np.asarray([features(p) for p in seq]) for seq, neg in zip(examples, negative)
                if neg == label] for label in (True, False)]
    if min(map(len, classes)) < 2:
        raise ValueError("Record at least two gesture examples and two Unknown examples.")
    def dataset(groups):
        return (np.concatenate([seq for group in groups for seq in group]),
                np.concatenate([np.full(len(seq), k) for k,group in enumerate(groups) for seq in group]))
    x,y = dataset([group[:-1] for group in classes])
    vx,vy = dataset([group[-1:] for group in classes])
    scores = {}
    for name in ("Forest", "MLP"):
        pred = confidence(name, fit(name,x,y), vx) >= threshold
        scores[name] = float(((pred[vy==1]).mean() + (~pred[vy==0]).mean()) / 2)
    name = max(scores, key=scores.get)
    if scores[name] <= .5:
        raise ValueError("Validation did not beat chance. Record more distinct examples.")
    model = fit(name,*dataset(classes))
    with TemporaryDirectory() as tmp:
        path = Path(tmp)/"model.xml"
        model.save(str(path))
        return dict(name=name, scores=scores, xml=path.read_text())


def restore(data):
    with TemporaryDirectory() as tmp:
        path = Path(tmp)/"model.xml"
        path.write_text(data["xml"])
        loader = cv2.ml.RTrees_load if data["name"] == "Forest" else cv2.ml.ANN_MLP_load
        return loader(str(path))
