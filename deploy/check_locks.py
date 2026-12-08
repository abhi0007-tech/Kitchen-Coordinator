"""Fail CI if requirements inputs and the Python/Linux locks disagree."""

from pathlib import Path
import re

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name


ROOT = Path(__file__).resolve().parents[1] / 'backend'


def pins(path):
    return {canonicalize_name(name): version for name, version in re.findall(
        r'^([A-Za-z0-9_.-]+)==([^\s\\]+)', path.read_text(), flags=re.M)}


def requirements(path):
    for line in path.read_text().splitlines():
        line = line.strip()
        if line.startswith('-r '):
            yield from requirements(path.parent / line[3:].strip())
        elif line and not line.startswith('#'):
            yield Requirement(line)


def main():
    runtime, development = pins(ROOT / 'requirements.lock'), pins(ROOT / 'requirements-dev.lock')
    assert runtime and development, 'Python lockfiles must not be empty'
    for name, version in runtime.items():
        assert development.get(name) == version, f'Development lock must use runtime pin for {name}'
    for name, locked in [('requirements.txt', runtime), ('requirements-dev.txt', development)]:
        for requirement in requirements(ROOT / name):
            if requirement.marker is None or requirement.marker.evaluate():
                version = locked.get(canonicalize_name(requirement.name))
                assert version and version in requirement.specifier, f'Regenerate lock: {requirement.name}'
    print('Python/Linux locks match declared requirements and share runtime pins.')


if __name__ == '__main__':
    main()
