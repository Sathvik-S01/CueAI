"""Provision a local pilot account without placing a password on a command line."""

import argparse
from getpass import getpass

from sqlalchemy.orm import Session

from .storage import Account, Directory, engine_for, pw_hash


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("username")
    parser.add_argument("--group",default="Cloud Support")
    parser.add_argument("--role",choices=("engineer","admin"),default="engineer")
    args = parser.parse_args()
    if not 1<=len(args.username.strip())<=80 or not 1<=len(args.group.strip())<=80:
        parser.error("Provide a username and group of 1-80 characters.")
    password = getpass("New password (at least 12 characters): ")
    if not 12<=len(password)<=256 or getpass("Confirm password: ")!=password:
        parser.error("Passwords must match and be 12-256 characters.")
    engine = engine_for("directory.sqlite")
    Directory.metadata.create_all(engine)
    with Session(engine) as db, db.begin():
        if db.get(Account,args.username):
            parser.error("Account already exists.")
        db.add(Account(username=args.username,password_hash=pw_hash(password),role=args.role,group_name=args.group))
    print("Account created.")


if __name__=="__main__":
    main()
