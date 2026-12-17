"""Local operator utility. Run without arguments to provision first-use accounts."""
import argparse
import secrets
from accounts import STARTERS, derive
from app import transaction

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--reset",metavar="USERNAME",help="generate a replacement password for an existing account")
    args=parser.parse_args()
    with transaction() as db:
        if args.reset:
            uid=args.reset.lower()
            if not db.execute("SELECT 1 FROM accounts WHERE id=?",(uid,)).fetchone():
                parser.exit(1,"Unknown username.\n")
            password=secrets.token_urlsafe(14)
            salt=secrets.token_hex(16)
            db.execute("UPDATE accounts SET salt=?,digest=? WHERE id=?",(salt,derive(password,salt),uid))
            db.execute("DELETE FROM logins WHERE person=?",(uid,))
            credentials=[(uid,"replacement",password)]
        else:
            credentials=[]
            for uid,(name,role) in STARTERS.items():
                if db.execute("SELECT digest FROM accounts WHERE id=?",(uid,)).fetchone()[0]!="locked": continue
                password=secrets.token_urlsafe(14)
                salt=secrets.token_hex(16)
                db.execute("UPDATE accounts SET salt=?,digest=? WHERE id=?",(salt,derive(password,salt),uid))
                credentials.append((uid,role,password))
    if credentials:
        print("Local pilot credentials - save these passwords privately.")
        for uid,role,password in credentials: print(f"{role:12}  {uid:8}  {password}")

if __name__=="__main__": main()
