# Private AI Engine
#
# Copyright 2026 Nexterday (https://github.com/Nexterday)
# Licensed under the PolyForm Noncommercial License 1.0.0, see the file LICENSE.

"""Trains one model. Runs as a program of its own, so that its memory is free again afterwards and it can be stopped at any time.

It reads job.json in the folder it is given, writes the finished model into the folder "model" there, and says how far it is in lines
of JSON. Nothing is loaded from the internet, and no program code that comes with a model is run.
"""

import json
import pathlib
import random
import shutil
import sys


def say(**data):
    print(json.dumps(data), flush=True)


def tokens(tokenizer, pair, instruction, longest):
    """Numbers of the tokens of one example, and how many of them at the beginning are the question."""
    before = [{'role': 'system', 'content': instruction}] if instruction else []
    before.append({'role': 'user', 'content': pair['question']})
    asked = tokenizer.apply_chat_template(before, tokenize=False, add_generation_prompt=True)
    whole = tokenizer.apply_chat_template([*before, {'role': 'assistant', 'content': pair['answer']}], tokenize=False)
    if not whole.startswith(asked):
        # Some templates write a question differently once it has an answer.
        whole = asked + pair['answer'] + (tokenizer.eos_token or '')
    first = tokenizer(asked, add_special_tokens=False)['input_ids']
    rest = tokenizer(whole[len(asked):], add_special_tokens=False)['input_ids']
    return (first + rest)[:longest], len(first)


def ready(tokenizer, pairs, job):
    """Examples as tokens. One whose question alone fills the space teaches nothing and is left out."""
    longest = job['settings']['longest']
    found = [tokens(tokenizer, pair, job['instruction'], longest) for pair in pairs]
    return [(numbers, start) for numbers, start in found if start < len(numbers)]


def better(before, after):
    """Whether the examples held back fit clearly better than before. A small difference is chance."""
    return after < before * 0.98


class Trainer:
    """Trains with the libraries that are installed."""

    def __init__(self, job):
        import peft
        import torch
        import transformers
        self.torch, self.job, self.settings = torch, job, job['settings']
        self.device = 'cuda' if torch.cuda.is_available() else 'mps' if torch.backends.mps.is_available() else 'cpu'
        half = self.device == 'cuda' and torch.cuda.is_bf16_supported()
        kind = torch.bfloat16 if half else torch.float32
        local = {'local_files_only': True, 'trust_remote_code': False}
        self.tokenizer = transformers.AutoTokenizer.from_pretrained(job['base'], **local)
        load = transformers.AutoModelForCausalLM.from_pretrained
        try:
            model = load(job['base'], dtype=kind, use_safetensors=True, **local)
        except TypeError:
            # The name of this setting before version 5 of the library.
            model = load(job['base'], torch_dtype=kind, use_safetensors=True, **local)
        model.config.use_cache = False
        model.gradient_checkpointing_enable()
        model.enable_input_require_grads()
        self.model = peft.get_peft_model(model, peft.LoraConfig(
            r=self.settings['rank'], lora_alpha=self.settings['rank'], lora_dropout=0.05, bias='none',
            target_modules='all-linear', task_type='CAUSAL_LM')).to(self.device)

    def loss(self, example):
        numbers, start = example
        ids = self.torch.tensor([numbers], device=self.device)
        labels = ids.clone()
        # Only the answer is learned, not the question.
        labels[:, :start] = -100
        return self.model(input_ids=ids, attention_mask=self.torch.ones_like(ids), labels=labels).loss

    def measure(self, examples):
        """How badly the model expects the answers, on average. Lower is better."""
        self.model.eval()
        with self.torch.no_grad():
            total = sum(float(self.loss(example)) for example in examples)
        return total / len(examples)

    def weights(self):
        return [weight for weight in self.model.parameters() if weight.requires_grad]

    def learn(self, examples, held, tell):
        """Train round after round and keep the round that fits the examples held back best."""
        torch, rounds, gather = self.torch, self.settings['rounds'], self.settings['gather']
        steps = rounds * -(-len(examples) // gather)
        optimizer = torch.optim.AdamW(self.weights(), lr=self.settings['rate'])
        plan = torch.optim.lr_scheduler.LambdaLR(optimizer, lambda step: max(0.05, 1 - step / steps))
        best, kept, done, order = None, None, 0, random.Random(1)
        for _ in range(rounds):
            order.shuffle(examples)
            self.model.train()
            for at in range(0, len(examples), gather):
                group = examples[at:at + gather]
                for example in group:
                    (self.loss(example) / len(group)).backward()
                torch.nn.utils.clip_grad_norm_(self.weights(), 1.0)
                optimizer.step()
                plan.step()
                optimizer.zero_grad()
                done += 1
                tell(done / steps)
            result = self.measure(held)
            if result != result:
                raise ArithmeticError()
            if best is not None and result >= best:
                # It begins to learn the examples by heart.
                break
            best, kept = result, [weight.detach().to('cpu', copy=True) for weight in self.weights()]
        with torch.no_grad():
            for weight, value in zip(self.weights(), kept):
                weight.copy_(value)
        return best

    def save(self, folder):
        """Write a complete model, because not every server can load an addition to one."""
        model = self.model.merge_and_unload()
        model.config.use_cache = True
        model.save_pretrained(folder)
        self.tokenizer.save_pretrained(folder)


def finish(base, folder):
    """Add what the model needs to be passed on: its licence, and the recipe for Ollama."""
    for path in pathlib.Path(base).iterdir():
        if path.is_file() and path.name.upper().startswith(('LICENSE', 'LICENCE', 'NOTICE')):
            shutil.copyfile(path, folder / path.name)
    (folder / 'Modelfile').write_text('FROM .\n', encoding='utf-8')


def run(folder, trainer=Trainer):
    job = json.loads((folder / 'job.json').read_text(encoding='utf-8'))
    say(progress=1)
    work = trainer(job)
    learn, held = (ready(work.tokenizer, job[part], job) for part in ('learn', 'held'))
    if not learn or not held:
        raise ValueError()
    say(progress=5)
    before = work.measure(held)
    after = work.learn(learn, held, lambda share: say(progress=5 + int(85 * share)))
    say(progress=92)
    work.save(folder / 'model')
    finish(job['base'], folder / 'model')
    say(report={'learned': len(learn), 'held': len(held), 'before': round(before, 4), 'after': round(after, 4),
                'better': better(before, after)})


def main():
    try:
        run(pathlib.Path(sys.argv[1]))
    except Exception as error:
        # The message can hold a text of an example, so only its kind is passed on.
        memory = isinstance(error, MemoryError) or 'OutOfMemory' in type(error).__name__ or 'out of memory' in str(error).lower()
        say(error='memory' if memory else 'library' if isinstance(error, ImportError) else 'training', kind=type(error).__name__)
        sys.exit(1)


if __name__ == '__main__':
    main()
